#!/usr/bin/env python3
"""Install or update the skills in a notes vault (Linux, macOS and Windows).

    python3 install.py <vault>              install both skills into <vault>/.claude/skills and <vault>/.agents/skills
    python3 install.py <vault> --code-only  update only code, tests and automation templates; keep SKILL.md, the
                                            weekly prompt, references/, settings.toml and course tables
                                            (e.g. translated copies)

Existing settings.toml and course tables are never overwritten. Nothing in the vault is deleted.
"""
import shutil
import sys
from pathlib import Path

SRC = Path(__file__).resolve().parent / "skills"
SKILLS = ("ilias-sync", "course-consolidate")
ALWAYS_SKIP = {"__pycache__", "settings.toml", "courses"}
CODE_ONLY_SKIP = {"SKILL.md", "weekly_integrate_prompt.md", "references"}


def copy(src: Path, dest: Path, skip: set[str]) -> None:
    for item in src.iterdir():
        if item.name in skip:
            continue
        target = dest / item.name
        if item.is_dir():
            target.mkdir(parents=True, exist_ok=True)
            copy(item, target, skip)
        else:
            shutil.copy2(item, target)


def install(vault: Path, code_only: bool = False) -> None:
    skip = ALWAYS_SKIP | (CODE_ONLY_SKIP if code_only else set())
    for tree in (".claude/skills", ".agents/skills"):
        for skill in SKILLS:
            dest = vault / tree / skill
            dest.mkdir(parents=True, exist_ok=True)
            copy(SRC / skill, dest, skip)
            # Configuration lives only in .claude/skills; copy the defaults once.
            if tree == ".claude/skills":
                if (SRC / skill / "settings.toml").exists() and not (dest / "settings.toml").exists():
                    shutil.copy2(SRC / skill / "settings.toml", dest / "settings.toml")
                if (SRC / skill / "courses").is_dir() and not (dest / "courses").exists():
                    shutil.copytree(SRC / skill / "courses", dest / "courses",
                                    ignore=shutil.ignore_patterns("__pycache__"))


def main(argv=None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if not argv or len(argv) > 2 or (len(argv) == 2 and argv[1] != "--code-only"):
        print(__doc__, file=sys.stderr)
        return 2
    vault = Path(argv[0]).resolve()
    if not vault.is_dir():
        print(f"not a folder: {vault}", file=sys.stderr)
        return 2
    install(vault, code_only=len(argv) == 2)
    print(f"Installed into {vault / '.claude' / 'skills'} and {vault / '.agents' / 'skills'}.")
    print(f"Next: run 'python3 .claude/skills/ilias-sync/scripts/ilias_sync.py doctor' in {vault}.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
