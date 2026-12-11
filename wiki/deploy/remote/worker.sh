#!/usr/bin/env bash
# Installed root-owned by the administrator; executed as tarak-wiki-deploy.
set -Eeuo pipefail
[[ "$(id -un)" == tarak-wiki-deploy ]] || exit 1
root=/opt/tarak-wiki/live
origin=https://github.com/EFCTO/bot.git
repo="$root/repository.git"
mkdir -p "$root/releases"
exec 9>"$root/deploy.lock"
flock -n 9 || { echo "Wiki deployment already running"; exit 1; }
if [[ ! -d "$repo" ]]; then
    git init --bare "$repo"
fi
git -C "$repo" -c core.hooksPath=/dev/null fetch --no-tags --depth=1 "$origin" refs/heads/main
commit="$(git -C "$repo" rev-parse --verify 'FETCH_HEAD^{commit}')"
release="$(mktemp -d "$root/releases/$commit.XXXXXXXX")"
chmod 0755 "$release"
git -C "$repo" archive "$commit" wiki | tar -xf - -C "$release"
python3 -m venv "$release/.venv"
"$release/.venv/bin/python" -m pip --disable-pip-version-check install -r "$release/wiki/requirements.txt"
(cd "$release" && .venv/bin/python -B -m unittest wiki.test_server -v)
printf '%s\n' "$commit" > "$release/REVISION"

previous=""
if [[ -L "$root/current" ]]; then
    previous="$(readlink -f "$root/current")"
    [[ "$previous" == "$root/releases/"* && -d "$previous" ]] || exit 1
elif [[ -e "$root/current" ]]; then
    echo "Unexpected current path"; exit 1
else
    python3 -c 'import socket; s=socket.socket(); s.setsockopt(socket.SOL_SOCKET,socket.SO_REUSEADDR,1); s.bind(("127.0.0.1",8095)); s.close()'
fi
switch_release() {
    ln -s "$1" "$root/.next.$$"
    mv -Tf "$root/.next.$$" "$root/current"
}
healthy() {
    local i
    for ((i=0; i<20; i++)); do
        if /usr/bin/systemctl is-active --quiet tarak-wiki.service &&
           curl --noproxy '*' -fsS --max-time 2 http://127.0.0.1:8095/health |
             python3 -c 'import json,sys; d=json.load(sys.stdin); sys.exit(0 if d.get("service")=="Tarak Wiki" and d.get("status")=="online" else 1)' 2>/dev/null; then
            return 0
        fi
        sleep 1
    done
    return 1
}
switch_release "$release"
if /usr/bin/sudo -n /usr/bin/systemctl restart tarak-wiki.service && healthy; then
    printf 'Wiki deployed: %s\n' "$commit"
    exit 0
fi
echo "Wiki deployment failed; attempting rollback" >&2
/usr/bin/sudo -n /usr/bin/systemctl stop tarak-wiki.service || true
if [[ -n "$previous" ]]; then
    switch_release "$previous"
    /usr/bin/sudo -n /usr/bin/systemctl restart tarak-wiki.service && healthy || echo "Rollback failed" >&2
else
    rm -f "$root/current"
fi
exit 1
