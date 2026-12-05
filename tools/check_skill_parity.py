#!/usr/bin/env python3
"""Check that a translated SKILL.md still matches the English one.

Usage: python3 tools/check_skill_parity.py <english SKILL.md> <translated SKILL.md>

Compares what an agent acts on, not the wording: the number of `##` sections (outside code blocks), the
script files mentioned (`*.py`, `*.sh`), the command-line options (`--flag`) and the
ilias_sync.py sub-commands in the command table. Exit code 0 when they match, 1 otherwise.
"""
import re
import sys
from pathlib import Path


def facts(text: str) -> dict[str, set[str] | int]:
    return {
        "sections": len(re.findall(r"^## ", re.sub(r"^```.*?^```", "", text, flags=re.M | re.S), re.M)),
        "scripts": set(re.findall(r"\b[\w-]+\.(?:py|sh)\b", text)),
        "options": set(re.findall(r"(?<![\w-])--[a-z][a-z-]+", text)),
        "commands": set(re.findall(r"^\| `([a-z]+)(?: [^`]*)?` \|", text, re.M)),
    }


def main(argv: list[str]) -> int:
    if len(argv) != 2:
        print(__doc__, file=sys.stderr)
        return 2
    a, b = (facts(Path(p).read_text(encoding="utf-8")) for p in argv)
    ok = True
    for key in a:
        if a[key] != b[key]:
            ok = False
            if isinstance(a[key], set):
                print(f"{key}: only in English: {sorted(a[key] - b[key])}; only in translation: {sorted(b[key] - a[key])}")
            else:
                print(f"{key}: English {a[key]}, translation {b[key]}")
    print("SKILL.md files match" if ok else "SKILL.md files differ")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
