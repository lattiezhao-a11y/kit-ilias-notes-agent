#!/usr/bin/env python3
"""Run the weekly integration prompt headless with Claude Code or Codex (stage 2). Works on Linux, macOS and Windows.

Usage, from the vault root:  python3 run_agent.py [claude|codex]   (default: $ILIAS_AGENT or claude)
"""
import os
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent


def command(agent: str, prompt: str, cwd: Path) -> list[str]:
    exe = shutil.which(agent)
    if exe is None:
        raise FileNotFoundError(f"{agent} not found in PATH")
    if agent == "claude":
        # Unattended: allow the tools the integration needs without prompts.
        return [exe, "-p", prompt, "--permission-mode", "acceptEdits",
                "--allowedTools", "Bash Read Edit Write Glob Grep Agent"]
    if agent == "codex":
        # workspace-write sandbox plus network for git push.
        return [exe, "exec", "--cd", str(cwd), "--sandbox", "workspace-write",
                "-c", "sandbox_workspace_write.network_access=true", prompt]
    raise ValueError("agent must be claude or codex")


def main(argv=None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    agent = argv[0] if argv else os.environ.get("ILIAS_AGENT", "claude")
    prompt = (HERE / "weekly_integrate_prompt.md").read_text(encoding="utf-8")
    try:
        cmd = command(agent, prompt, Path.cwd())
    except (FileNotFoundError, ValueError) as e:
        print(e, file=sys.stderr)
        return 2
    return subprocess.run(cmd).returncode


if __name__ == "__main__":
    sys.exit(main())
