#!/bin/sh
# Install the weekly systemd user timer.
#   install.sh <vault>                 stage 1 only (sync + PDF->Markdown); run stage 2 yourself
#   install.sh <vault> claude|codex    stage 1, then stage 2 with that agent automatically
set -eu
[ $# -ge 1 ] || { echo "usage: $0 <vault> [claude|codex]" >&2; exit 2; }
vault=$(cd "$1" && pwd); agent=${2:-}
here=$(cd "$(dirname "$0")" && pwd)
skills=$(realpath --relative-to="$vault" "$here/../..")
dest=${XDG_CONFIG_HOME:-$HOME/.config}/systemd/user
mkdir -p "$dest"
onevent=""
if [ -n "$agent" ]; then
  case "$agent" in claude|codex) ;; *) echo "agent must be claude or codex" >&2; exit 2 ;; esac
  onevent="OnSuccess=ilias-weekly-integrate.service
OnFailure=ilias-weekly-integrate.service"
fi
render() {
  # $1 template name; replace placeholders
  awk -v v="$vault" -v p="$(command -v python3)" -v s="$skills" -v a="$agent" -v o="$onevent" '
    { gsub(/@VAULT@/, v); gsub(/@PYTHON@/, p); gsub(/@SKILLS@/, s); gsub(/@AGENT@/, a) }
    /^@ONEVENT@$/ { if (o != "") print o; next }
    { print }' "$here/systemd/$1" > "$dest/$1"
}
render ilias-weekly-sync.service
render ilias-weekly-sync.timer
[ -n "$agent" ] && render ilias-weekly-integrate.service
systemctl --user daemon-reload
systemctl --user enable --now ilias-weekly-sync.timer
systemctl --user list-timers ilias-weekly-sync.timer --no-pager
