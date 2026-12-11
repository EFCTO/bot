#!/usr/bin/env bash
# One-time setup. Administrator must review this script and its unit templates first.
set -Eeuo pipefail
die() { printf 'ERROR: %s\n' "$*" >&2; exit 1; }
[[ $EUID -eq 0 && $# -eq 1 ]] || die "Usage: sudo bash wiki/deploy/remote/install.sh BOT_LINUX_USER"
bot_user="$1"
[[ "$bot_user" =~ ^[a-z_][a-z0-9_-]*$ && "$bot_user" != root && "$bot_user" != tarak-wiki-deploy ]] || die "Use a separate non-root bot account."
id "$bot_user" >/dev/null || die "Bot account does not exist."
[[ "$(id -u "$bot_user")" != 0 ]] || die "Bot must not run as root."
[[ -d /run/systemd/system ]] || die "systemd is required."
for cmd in git python3 curl sudo visudo systemctl useradd getent flock tar; do
    command -v "$cmd" >/dev/null || die "Missing prerequisite: $cmd"
done
[[ -x /usr/bin/sudo && -x /usr/bin/systemctl ]] || die "Expected standard binary paths."
base="$(cd -- "$(dirname -- "$0")" && pwd -P)"
root=/opt/tarak-wiki
deploy_unit=/etc/systemd/system/tarak-wiki-deploy.service
wiki_unit=/etc/systemd/system/tarak-wiki.service
rule=/etc/sudoers.d/tarak-wiki-deploy
worker=/usr/local/libexec/tarak-wiki-deploy-worker
for path in "$root" "$deploy_unit" "$wiki_unit" "$rule" "$worker"; do
    [[ ! -e "$path" && ! -L "$path" ]] || die "Existing path: $path. Administrator must review/migrate it; do not overwrite."
done
for service in tarak-wiki.service tarak-wiki-deploy.service; do
    [[ -z "$(systemctl show "$service" -p FragmentPath --value)" ]] || die "Existing service: $service"
done
if getent passwd tarak-wiki-deploy >/dev/null || getent group tarak-wiki-deploy >/dev/null; then
    die "Deployment account already exists; administrator must review."
fi
tmp="$(mktemp)"
trap 'rm -f "$tmp"' EXIT
cat > "$tmp" <<EOF
$bot_user ALL=(root) NOPASSWD: /usr/bin/systemctl start tarak-wiki-deploy.service
tarak-wiki-deploy ALL=(root) NOPASSWD: /usr/bin/systemctl restart tarak-wiki.service, /usr/bin/systemctl stop tarak-wiki.service
EOF
chmod 0440 "$tmp"
visudo -cf "$tmp"
useradd --system --user-group --home-dir "$root/live" --shell /usr/sbin/nologin tarak-wiki-deploy
install -d -o root -g root -m 0755 "$root"
install -d -o tarak-wiki-deploy -g tarak-wiki-deploy -m 0755 "$root/live"
ln -s "$root/live/current" "$root/current"
install -d -o root -g root -m 0755 /usr/local/libexec
install -o root -g root -m 0755 "$base/worker.sh" "$worker"
install -o root -g root -m 0644 "$base/tarak-wiki-deploy.service" "$deploy_unit"
install -o root -g root -m 0644 "$base/../tarak-wiki.service" "$wiki_unit"
install -o root -g root -m 0440 "$tmp" "$rule"
systemctl daemon-reload
systemctl enable tarak-wiki.service
printf 'Remote deploy provisioned. The first !deploy_dash builds and starts the Wiki.\n'
