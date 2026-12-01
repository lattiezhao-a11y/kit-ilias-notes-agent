#!/usr/bin/env python3
"""Check that Obsidian links [[...]] / ![[...]] added during consolidation resolve (file exists, #heading exists).

Usage (standard library only):
    python3 check_links.py <vault root> <course dir> [new-file-to-check-in-full.md...]

Scope: the lines the course directory has added relative to HEAD in git (differences that only change line endings
are ignored), plus any whole new files given on the command line. Outside a git repository only the given files
are checked.

Resolution rules (a subset of Obsidian's): the link target is looked up relative to the course directory, the vault
root and the containing folder in turn; if none matches, a unique file is matched by path suffix across the whole
vault. `#page=N` is not checked; any other `#heading` must be a heading text in the target md.
Exit code: 0 all links resolve; 1 broken links (listed one per line).
"""
import re
import subprocess
import sys
from pathlib import Path

from i18n import L

LINK_RE = re.compile(r"!?\[\[([^\]|#]*)(#[^\]|]*)?(\|[^\]]*)?\]\]")
HEADING_RE = re.compile(r"^#{1,6}\s+(.*?)\s*$")


def added_lines(vault: Path, course: Path) -> list[tuple[Path, str]]:
    try:
        diff = subprocess.run(["git", "-C", str(vault), "diff", "HEAD", "-U0", "--ignore-cr-at-eol", "--",
                               str(course.resolve().relative_to(vault.resolve()))],
                              capture_output=True, text=True, check=True).stdout
    except (subprocess.CalledProcessError, FileNotFoundError, ValueError):
        return []
    out, cur = [], None
    for line in diff.splitlines():
        if line.startswith("+++ "):
            cur = vault / line[6:] if line.startswith("+++ b/") else None
        elif line.startswith("+") and cur is not None:
            out.append((cur, line[1:]))
    return out


def check(vault: Path, course: Path, lines: list[tuple[Path, str]]) -> tuple[int, list[str]]:
    index: dict[str, list[Path]] = {}
    for p in vault.rglob("*"):
        if ".git" not in p.parts:
            index.setdefault(p.name, []).append(p)
    heads: dict[Path, set[str]] = {}

    def headings(f: Path) -> set[str]:
        if f not in heads:
            heads[f] = {m.group(1) for l in f.read_text(encoding="utf-8", errors="ignore").splitlines()
                        if (m := HEADING_RE.match(l))}
        return heads[f]

    n, bad = 0, []
    for f, line in lines:
        for m in LINK_RE.finditer(line):
            n += 1
            target, anchor = m.group(1).strip().rstrip("\\"), m.group(2)
            if anchor:
                anchor = anchor.rstrip("\\")  # in tables, [[a#b\|c]]: the backslash only escapes the alias separator
            cands = []
            if not target:
                cands = [f]
            else:
                for base in (course, vault, f.parent):
                    cands += [base / t for t in (target, target + ".md") if (base / t).exists()]
                if not cands:
                    name = Path(target).name
                    cands = [p for p in index.get(name, []) + index.get(name + ".md", [])
                             if p.as_posix().endswith(target) or p.as_posix().endswith(target + ".md")]
            if not cands:
                bad.append(f"MISSING {f.name}: {m.group(0)[:120]}")
            elif anchor and not anchor.startswith("#page") and cands[0].suffix == ".md" \
                    and anchor[1:].strip() not in headings(cands[0]):
                bad.append(f"ANCHOR  {f.name}: {m.group(0)[:120]}")
    return n, bad


def main(argv=None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if len(argv) < 2:
        print(__doc__, file=sys.stderr)
        return 2
    vault, course = Path(argv[0]), Path(argv[1])
    lines = added_lines(vault, course)
    for f in argv[2:]:
        p = Path(f)
        lines += [(p, l) for l in p.read_text(encoding="utf-8").splitlines()]
    n, bad = check(vault, course, lines)
    for b in bad:
        print(b)
    print(L(f"链接 {n} 条，坏 {len(bad)} 条", f"{n} links, {len(bad)} broken"))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
