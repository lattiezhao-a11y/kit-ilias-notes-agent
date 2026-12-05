#!/bin/sh
# Install or update the skills in a notes vault.
#   ./install.sh <vault>              install both skills into <vault>/.claude/skills and <vault>/.agents/skills
#   ./install.sh <vault> --code-only  update only code, tests and automation templates; keep SKILL.md,
#                                      the weekly prompt, references/, settings.toml and course tables (e.g. translated copies)
# Existing settings.toml and course tables are never overwritten.
set -eu
[ $# -ge 1 ] || { echo "usage: $0 <vault> [--code-only]" >&2; exit 2; }
vault=$(cd "$1" && pwd); mode=${2:-full}
src=$(cd "$(dirname "$0")/skills" && pwd)
command -v rsync >/dev/null || { echo "rsync is required" >&2; exit 2; }
for tree in .claude/skills .agents/skills; do
  for skill in ilias-sync course-consolidate; do
    dest="$vault/$tree/$skill"
    mkdir -p "$dest"
    if [ "$mode" = --code-only ]; then
      rsync -a --exclude __pycache__ --exclude 'SKILL.md' --exclude 'weekly_integrate_prompt.md' --exclude 'references/' \
        --exclude 'settings.toml' --exclude 'courses/' "$src/$skill/" "$dest/"
    else
      rsync -a --exclude __pycache__ --exclude 'settings.toml' --exclude 'courses/' "$src/$skill/" "$dest/"
    fi
    # Configuration lives only in .claude/skills; copy the defaults once.
    if [ "$tree" = .claude/skills ]; then
      [ -e "$dest/settings.toml" ] || cp "$src/$skill/settings.toml" "$dest/settings.toml"
      if [ -d "$src/$skill/courses" ] && [ ! -d "$dest/courses" ]; then cp -r "$src/$skill/courses" "$dest/courses"; fi
    fi
  done
done
echo "Installed into $vault/.claude/skills and $vault/.agents/skills."
echo "Next: run 'python3 .claude/skills/ilias-sync/scripts/ilias_sync.py doctor' in $vault."
