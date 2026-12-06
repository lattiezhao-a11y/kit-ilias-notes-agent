#!/usr/bin/env python3
"""Check that links added during consolidation resolve (file exists, #heading exists).
Both styles are checked: Obsidian links [[...]] / ![[...]] and standard Markdown links [text](path) / ![](path).

Usage (standard library only):
    python3 check_links.py <vault root> <course dir> [new-file-to-check-in-full.md...]

Scope: the lines the course directory has added relative to HEAD in git (differences that only change line endings
are ignored), plus any whole new files given on the command line. Outside a git repository only the given files
are checked.

Resolution rules (a subset of Obsidian's): the link target is looked up relative to the course directory, the vault
root and the containing folder in turn; if none matches, a unique file is matched by path suffix across the whole
vault. `#page=N` is not checked; any other `#heading` must be a heading text in the target md.
Markdown links: the path is relative to the containing file's folder (URL-encoded, optionally in <...>); web links
(http:, mailto: ...) are skipped; `#anchor` must be the GitHub-style slug of a heading in the target md
(lowercase, punctuation removed, spaces to `-`, repeated headings get `-1`, `-2` ...).
Exit code: 0 all links resolve; 1 broken links (listed one per line).
"""
import re
import subprocess
import sys
from pathlib import Path
from urllib.parse import unquote

from i18n import L

LINK_RE = re.compile(r"!?\[\[([^\]|#]*)(#[^\]|]*)?(\|[^\]]*)?\]\]")
HEADING_RE = re.compile(r"^#{1,6}\s+(.*?)\s*$")
MD_LINK_RE = re.compile(r"!?\[(?:[^\]\\]|\\.)*\]\(\s*(<[^>]*>|[^)\s]*)(?:\s+\"[^\"]*\")?\s*\)")
URL_RE = re.compile(r"^[a-zA-Z][a-zA-Z0-9+.-]*:")


def slug(heading: str) -> str:
    """GitHub-style anchor of a heading."""
    return re.sub(r"[^\w\- ]", "", heading.strip().lower()).replace(" ", "-")


def slugs(headings: list[str]) -> set[str]:
    out, seen = set(), {}
    for h in headings:
        s = slug(h)
        n = seen.get(s, 0)
        out.add(s if n == 0 else f"{s}-{n}")
        seen[s] = n + 1
    return out


def added_lines(vault: Path, course: Path) -> list[tuple[Path, str]]:
    try:
        diff = subprocess.run(["git", "-C", str(vault), "diff", "HEAD", "-U0", "--ignore-cr-at-eol", "--",
                               str(course.resolve().relative_to(vault.resolve()))],
                              capture_output=True, text=True, encoding="utf-8", errors="replace", check=True).stdout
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
    heads: dict[Path, list[str]] = {}

    def heading_list(f: Path) -> list[str]:
        if f not in heads:
            heads[f] = [m.group(1) for l in f.read_text(encoding="utf-8", errors="ignore").splitlines()
                        if (m := HEADING_RE.match(l))]
        return heads[f]

    def headings(f: Path) -> set[str]:
        return set(heading_list(f))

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
        for m in MD_LINK_RE.finditer(line):
            raw = m.group(1).strip()
            if raw.startswith("<") and raw.endswith(">"):
                raw = raw[1:-1]
            if not raw or URL_RE.match(raw):
                continue
            n += 1
            path, _, anchor = raw.partition("#")
            target = (f.parent / unquote(path)) if path else f
            if not target.exists():
                bad.append(f"MISSING {f.name}: {m.group(0)[:120]}")
            elif anchor and not anchor.startswith("page=") and target.suffix == ".md" \
                    and unquote(anchor) not in slugs(heading_list(target)):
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
