#!/bin/sh
# Run the weekly integration prompt headless with Claude Code or Codex.
# ILIAS_AGENT=claude (default) | codex. Run from the vault root.
set -eu
here=$(cd "$(dirname "$0")" && pwd)
prompt=$(cat "$here/weekly_integrate_prompt.md")
case "${ILIAS_AGENT:-claude}" in
  claude)
    # Unattended: allow the tools the integration needs without prompts.
    exec claude -p "$prompt" --permission-mode acceptEdits \
      --allowedTools "Bash Read Edit Write Glob Grep Agent" ;;
  codex)
    # workspace-write sandbox plus network for git push.
    exec codex exec --cd "$PWD" --sandbox workspace-write \
      -c sandbox_workspace_write.network_access=true "$prompt" ;;
  *) echo "ILIAS_AGENT must be claude or codex" >&2; exit 2 ;;
esac
