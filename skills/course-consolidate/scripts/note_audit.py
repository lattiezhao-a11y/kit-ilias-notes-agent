#!/usr/bin/env python3
"""Mechanical acceptance checks for consolidated notes (the countable part of the acceptance criteria).

Usage (standard library only, run from anywhere):
    python3 note_audit.py <vault root> <course dir> [--all] [--files F ...] [--backup-dir DIR]

Scope: by default the sections of the course's Markdown files that contain lines added relative to HEAD in git
(line-ending-only changes ignored). `--all` audits every Markdown file of the course in full (the course's
`_complete.md` files and the question banks); `--files` audits the given files in full.
`_md/`, `_txt/` and `Original/` folders are never audited (they are intermediate files or originals).

Checks (criterion numbers as in SKILL.md "Acceptance criteria"):
  C1 FORMULA-INTRO  a display formula (or a run of consecutive display formulas) has no sentence before it
                    (it follows a heading or nothing; a fold title counts when the line above the fold is text)
  C4 FORMULA-RUN    more than 3 display formulas in a row without a line of text between them
  C5 PRACTICE-LINKS a topic (## or ### section) of a main note has more than 2 links to specific bank tasks;
                    links to a whole bank file (no #anchor) are not counted
  C6 NO-SOURCE      a block of added lines between two headings has no `<!-- src: ... -->` marker
                    (only in git mode; supplements that are not from the lecture use `<!-- src: supplement -->`)
  C7 LINK / HEADING broken links (check_links.py rules); with --backup-dir also removed or renamed headings
                    compared with the backup of each file (heading_diff.py rules)

Criteria 2 and 3 (learning chain, method families) need reading and are checked by the reader review in SKILL.md.
Exit code: 0 nothing found; 1 findings (one per line, `C<n> <code> <file>:<line>: <detail>`); 2 usage error.
"""
import argparse
import re
import subprocess
import sys
from pathlib import Path

import check_links
import heading_diff
from i18n import L

HEADING_RE = re.compile(r"^(#{1,6})[ \t]+(.+?)[ \t]*$")
FENCE_RE = re.compile(r"^(```|~~~)")
CALLOUT_RE = re.compile(r"^\[![\w-]+\][+-]?")
BANK_RE = re.compile(r"(?:Uebung|Altklausur)/Aufgabe/")
OBS_LINK_RE = re.compile(r"\[\[([^\]|]*)(?:\|[^\]]*)?\]\]")
MD_LINK_RE = re.compile(r"\[(?:[^\]\\]|\\.)*\]\(\s*(<[^>]*>|[^)\s]*)")
SKIP_PARTS = {"_md", "_txt", "Original"}
MAX_RUN = 3
MAX_PRACTICE = 2


def strip_quote(line: str) -> str:
    """Content of a line without callout/blockquote prefixes."""
    s = line.strip()
    while s.startswith(">"):
        s = s[1:].lstrip()
    return s


def classify(lines: list[str]) -> list[str]:
    """Kind of each line: blank, heading, fence (inside or delimiting code), formula, fold (callout title), text."""
    kinds, fence, in_math = [], False, False
    for raw in lines:
        s = strip_quote(raw)
        if FENCE_RE.match(s):
            fence = not fence
            kinds.append("fence")
        elif fence:
            kinds.append("fence")
        elif in_math:
            kinds.append("formula")
            if s.endswith("$$"):
                in_math = False
        elif s.startswith("$$"):
            kinds.append("formula")
            if not (len(s) > 2 and s.endswith("$$")):
                in_math = True
        elif not s or s in ("<details>", "</details>"):
            kinds.append("blank")
        elif HEADING_RE.match(raw.strip()) and not raw.lstrip().startswith(">"):
            kinds.append("heading")
        elif CALLOUT_RE.match(s) or s.startswith("<summary>") or s.startswith("<details><summary>"):
            kinds.append("fold")
        else:
            kinds.append("text")
    return kinds


def sections(lines: list[str], kinds: list[str]) -> list[tuple[int, int]]:
    """(start, end) of each ## / ### section (end exclusive); the part before the first heading is a section too."""
    starts = [0] + [i for i, k in enumerate(kinds) if k == "heading" and len(HEADING_RE.match(lines[i].strip()).group(1)) <= 3]
    starts = sorted(set(starts))
    return [(s, starts[n + 1] if n + 1 < len(starts) else len(lines)) for n, s in enumerate(starts)]


def formula_findings(lines, kinds, rng) -> list[tuple[int, str, str]]:
    """C1 and C4 inside the line range rng."""
    out = []
    raw_blocks = []  # split formula lines into blocks: a block opened with $$ ... $$ or a one-line $$...$$
    i = 0
    while i < len(lines):
        if kinds[i] == "formula":
            s = strip_quote(lines[i])
            j = i
            if not (len(s) > 2 and s.endswith("$$")):
                while j + 1 < len(lines) and kinds[j + 1] == "formula":
                    j += 1
                    if strip_quote(lines[j]).endswith("$$"):
                        break
            raw_blocks.append((i, j))
            i = j + 1
        else:
            i += 1
    # group blocks into runs: only blank lines between them
    runs, cur = [], []
    for b in raw_blocks:
        if cur and all(kinds[k] == "blank" for k in range(cur[-1][1] + 1, b[0])):
            cur.append(b)
        else:
            if cur:
                runs.append(cur)
            cur = [b]
    if cur:
        runs.append(cur)
    for run in runs:
        first = run[0][0]
        if not (rng[0] <= first < rng[1]):
            continue
        # a fold title right before the formula is fine when the visible line above the fold introduces it
        prev = next((kinds[k] for k in range(first - 1, -1, -1) if kinds[k] not in ("blank", "fold")), None)
        if prev in (None, "heading"):
            out.append((first, "C1 FORMULA-INTRO", L("公式前没有说明它算什么的句子", "no sentence before the formula saying what it computes")))
        if len(run) > MAX_RUN:
            out.append((first, "C4 FORMULA-RUN", L(f"连续 {len(run)} 个公式块，中间没有文字", f"{len(run)} display formulas in a row without text")))
    return out


def bank_links(line: str) -> list[str]:
    """Targets of links to specific bank tasks (with #anchor) in a line."""
    targets = [m.group(1) for m in OBS_LINK_RE.finditer(line)]
    targets += [m.group(1).strip("<>") for m in MD_LINK_RE.finditer(line)]
    return [t for t in targets if BANK_RE.search(t) and "#" in t]


def practice_findings(lines, kinds, sec) -> list[tuple[int, str, str]]:
    n = sum(len(bank_links(lines[i])) for i in range(*sec) if kinds[i] == "text")
    if n > MAX_PRACTICE:
        return [(sec[0], "C5 PRACTICE-LINKS", L(f"这个主题有 {n} 条指向具体题目的练习链接（最多 {MAX_PRACTICE} 条）",
                                               f"{n} links to specific bank tasks in this topic (at most {MAX_PRACTICE})"))]
    return []


def source_findings(lines, kinds, added: set[int]) -> list[tuple[int, str, str]]:
    """C6: in every section, the added lines (if they contain text or formulas) include a src marker."""
    out = []
    for sec in sections(lines, kinds):
        mine = [i for i in sorted(added) if sec[0] <= i < sec[1] and kinds[i] != "heading"]
        if any(kinds[i] in ("text", "formula") for i in mine) and not any("<!-- src:" in lines[i] for i in mine):
            out.append((mine[0], "C6 NO-SOURCE", L("新增内容没有来源标记 <!-- src: … -->", "added content has no <!-- src: … --> marker")))
    return out


def is_bank(path: Path) -> bool:
    return BANK_RE.search(path.as_posix()) is not None


def audit_file(path: Path, added: set[int] | None) -> list[tuple[int, str, str]]:
    """Findings for one file; added=None audits the whole file, else only sections touching the added lines."""
    lines = path.read_text(encoding="utf-8", errors="ignore").splitlines()
    kinds = classify(lines)
    out = []
    for sec in sections(lines, kinds):
        if added is not None and not any(sec[0] <= i < sec[1] for i in added):
            continue
        out += formula_findings(lines, kinds, sec)
        if not is_bank(path):
            out += practice_findings(lines, kinds, sec)
    if added:
        out += source_findings(lines, kinds, added)
    return sorted(set(out))


def added_line_numbers(vault: Path, course: Path) -> dict[Path, set[int]]:
    """{file: 0-based numbers of lines added relative to HEAD} for Markdown files of the course."""
    try:
        diff = subprocess.run(["git", "-C", str(vault), "diff", "HEAD", "-U0", "--ignore-cr-at-eol", "--",
                               str(course.resolve().relative_to(vault.resolve()))],
                              capture_output=True, text=True, encoding="utf-8", errors="replace", check=True).stdout
    except (subprocess.CalledProcessError, FileNotFoundError, ValueError):
        return {}
    out, cur, n = {}, None, 0
    for line in diff.splitlines():
        if line.startswith("+++ "):
            cur = vault / line[6:] if line.startswith("+++ b/") and line.endswith(".md") else None
        elif line.startswith("@@") and cur is not None:
            m = re.search(r"\+(\d+)", line)
            n = int(m.group(1)) - 1
        elif cur is not None and line.startswith("+"):
            out.setdefault(cur, set()).add(n)
            n += 1
    return {p: s for p, s in out.items() if not (SKIP_PARTS & set(p.parts)) and p.exists()}


def course_files(course: Path) -> list[Path]:
    return sorted(p for p in course.rglob("*.md") if not (SKIP_PARTS & set(p.relative_to(course).parts))
                  and not p.name.startswith(".") and ".backup" not in p.name)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=L("整合后笔记的可量化验收检查", __doc__.splitlines()[0]))
    ap.add_argument("vault")
    ap.add_argument("course")
    ap.add_argument("--all", action="store_true", help=L("检查本课所有 md 的全文", "audit all Markdown files of the course in full"))
    ap.add_argument("--files", nargs="+", default=[], help=L("检查这些文件的全文", "audit these files in full"))
    ap.add_argument("--backup-dir", help=L("整合前的备份目录（按课程内相对路径找备份，比较标题）",
                                           "backup folder from before the consolidation (backups found by path inside the course; headings compared)"))
    a = ap.parse_args(argv)
    vault, course = Path(a.vault).resolve(), Path(a.course).resolve()
    if not course.is_dir():
        print(L(f"课程目录不存在：{course}", f"Course folder not found: {course}"), file=sys.stderr)
        return 2
    scope: dict[Path, set[int] | None] = {}
    if a.all:
        scope = {p: None for p in course_files(course)}
    else:
        scope = dict(added_line_numbers(vault, course))
    for f in a.files:
        scope[Path(f).resolve()] = None
    findings = []
    link_lines = []
    for path, added in sorted(scope.items()):
        rel = path.relative_to(course) if path.is_relative_to(course) else path
        for i, code, msg in audit_file(path, added):
            findings.append(f"{code} {rel}:{i + 1}: {msg}")
        text = path.read_text(encoding="utf-8", errors="ignore").splitlines()
        link_lines += [(path, text[i]) for i in (sorted(added) if added is not None else range(len(text)))]
        if a.backup_dir:
            backup = Path(a.backup_dir) / rel
            if backup.exists():
                d = heading_diff.diff(backup.read_text(encoding="utf-8", errors="ignore"), "\n".join(text))
                for r in d["removed"]:
                    findings.append(f"C7 HEADING {rel}: " + L(f"标题被删除：{r['title']}", f"heading removed: {r['title']}"))
                for r in d["renamed"]:
                    findings.append(f"C7 HEADING {rel}: " + L(f"标题可能被改名：{r['old']} -> {r['new']}", f"heading possibly renamed: {r['old']} -> {r['new']}"))
    _, bad = check_links.check(vault, course, link_lines)
    findings += [f"C7 LINK {b}" for b in bad]
    for f in findings:
        print(f)
    print(L(f"检查了 {len(scope)} 个文件，发现 {len(findings)} 处问题", f"Audited {len(scope)} files, {len(findings)} findings"))
    return 1 if findings else 0


if __name__ == "__main__":
    sys.exit(main())
