#!/usr/bin/env bash
# Run only from a trusted, reviewed Git checkout: sudo bash wiki/deploy/deploy.sh
set -Eeuo pipefail

die() { printf 'ERROR: %s\n' "$*" >&2; exit 1; }

[[ $EUID -eq 0 ]] || die "Run via sudo from a non-root deployment account."
builder="$(printenv SUDO_USER || true)"
[[ -n "$builder" && "$builder" != root ]] || die "Use sudo from a non-root account."
id "$builder" >/dev/null || die "Invalid deployment account."
[[ -d /run/systemd/system ]] || die "A running systemd host is required."
for command in git python3 systemctl runuser flock curl tar; do
    command -v "$command" >/dev/null || die "Missing prerequisite: $command"
done

repo="$(cd -- "$(dirname -- "$0")/../.." && pwd -P)"
root=/opt/tarak-wiki
unit=/etc/systemd/system/tarak-wiki.service
service=tarak-wiki.service
install -d -m 0755 "$root" "$root/releases"
exec 9>"$root/deploy.lock"
flock -n 9 || die "Another Wiki deployment is running."

as_builder() { runuser -u "$builder" -- "$@"; }
commit="$(as_builder git -C "$repo" rev-parse --verify HEAD)"
as_builder git -C "$repo" diff --quiet HEAD -- wiki || die "Commit Wiki changes before deploying."
[[ -z "$(as_builder git -C "$repo" ls-files --others --exclude-standard -- wiki)" ]] || die "Untracked Wiki files exist; commit or remove them."
source_unit="$repo/wiki/deploy/tarak-wiki.service"
[[ -f "$source_unit" ]] || die "Service template missing."
fragment="$(systemctl show "$service" -p FragmentPath --value)"
[[ -z "$fragment" || "$fragment" == "$unit" ]] || die "A different Wiki unit is already installed: $fragment"
if [[ -e "$unit" || -L "$unit" ]]; then
    [[ -f "$unit" && ! -L "$unit" ]] || die "Existing unit is not a regular file."
    cmp -s "$unit" "$source_unit" || die "Existing unit differs. Ask the server administrator to review and update it manually."
fi

previous=""
if [[ -L "$root/current" ]]; then
    previous="$(readlink -f "$root/current")"
    [[ "$previous" == "$root/releases/"* && -d "$previous" ]] || die "Unexpected current release."
elif [[ -e "$root/current" ]]; then
    die "Unexpected current path (not a symlink)."
else
    if systemctl is-active --quiet "$service"; then
        die "A Wiki service is running outside the managed release directory."
    fi
    # Detect a conflicting listener before attempting the initial deployment.
    python3 -c 'import socket; s=socket.socket(); s.setsockopt(socket.SOL_SOCKET,socket.SO_REUSEADDR,1); s.bind(("127.0.0.1",8095)); s.close()' \
        || die "127.0.0.1:8095 is unavailable; do not stop unrelated services."
fi

release="$(mktemp -d "$root/releases/$commit.XXXXXXXX")"
chown "$builder:$(id -gn "$builder")" "$release"
chmod 0755 "$release"
printf 'Building Wiki release %s\n' "$commit"
# Archive only tracked Wiki files, not bot code, .env files or local changes.
as_builder git -C "$repo" archive "$commit" wiki | as_builder tar -xf - -C "$release"
as_builder python3 -m venv "$release/.venv"
as_builder "$release/.venv/bin/python" -m pip --disable-pip-version-check install -r "$release/wiki/requirements.txt"
as_builder bash -c 'cd "$1" && .venv/bin/python -B -m unittest wiki.test_server -v' _ "$release"
printf '%s\n' "$commit" > "$release/REVISION"
# Runtime service cannot modify its executable code or dependency environment.
chown -Rh root:root "$release"
chmod -R a+rX,go-w "$release"

if [[ ! -e "$unit" ]]; then
    install -m 0644 "$release/wiki/deploy/tarak-wiki.service" "$unit"
fi

switch_release() {
    local target="$1" next="$root/.next.$$"
    ln -s "$target" "$next"
    mv -Tf "$next" "$root/current"
}
healthy() {
    local i
    for ((i=0; i<20; i++)); do
        if systemctl is-active --quiet "$service" &&
           curl --noproxy '*' -fsS --max-time 2 http://127.0.0.1:8095/health |
             python3 -c 'import json,sys; d=json.load(sys.stdin); sys.exit(0 if d.get("service")=="Tarak Wiki" and d.get("status")=="online" else 1)' 2>/dev/null; then
            return 0
        fi
        sleep 1
    done
    return 1
}

switch_release "$release"
if systemctl daemon-reload && systemctl restart "$service" && healthy && systemctl enable "$service"; then
    printf 'Deployed %s\nLocal: http://127.0.0.1:8095/\n' "$commit"
    exit 0
fi

printf 'Deployment failed. Rolling back Wiki only.\n' >&2
systemctl stop "$service" || true
if [[ -n "$previous" ]]; then
    switch_release "$previous"
    if systemctl restart "$service" && healthy; then
        printf 'Previous release restored: %s\n' "$previous" >&2
    else
        printf 'Rollback failed; inspect journalctl -u tarak-wiki.\n' >&2
    fi
else
    rm -f "$root/current"
    systemctl disable "$service" || true
fi
exit 1
