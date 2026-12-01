#!/usr/bin/env python3
"""Apply draft blocks written by read-only subagents to course notes and question banks (run after the main session has reviewed them).

Usage (standard library only):
    python3 apply_drafts.py <course dir> <draft.md...> [--note <main note file name>] [--new <draft.md>=<target relative path>...]
                            [--backup-dir <dir>] [--write]

Without --write it is a dry run: all blocks are parsed, every anchor and replacement text is checked, the planned
changes are printed, and no file is written.

Draft block format (blocks are separated by a line containing only `@@@`; anything in a block outside the `@@`
directives is ignored):

    @@ BANK: Uebung/Aufgabe/02_MIMA.md      <- optional; defaults to the main note; may carry a `Courses/<course>/` prefix
    @@ UNDER: ### 2.3 控制信号              <- must equal a heading line in the target file exactly; END appends to the end of the file
    @@ AFTER: ## 第 2 章                    <- optional: if the heading occurs several times, only the first one after this line counts
    <content to append>
    @@@

    @@ BANK: ...                              <- optional
    @@ FIX
    OLD:
    ```
    <text that occurs exactly once in the target file>
    ```
    NEW:
    ```
    <replacement text>
    ```
    @@@

Rules:
- An UNDER block is appended at the end of that heading's section (before the next heading of the same or a higher
  level; for level-3 and deeper headings a line containing only `---` also ends the section). `#` lines inside code
  blocks are not headings. Several blocks appended at the same anchor keep their order from the draft.
- The OLD text of a FIX must occur exactly once, otherwise the whole run fails and nothing is written.
- Every file keeps its original line endings (CRLF files are written back as CRLF).
- With --write, each file to be changed is first copied unchanged into --backup-dir (existing backups are not
  overwritten); a --new target that already exists is an error.
- Exit codes: 0 success; 1 a block could not be matched (nothing is written); 2 bad arguments.
"""
import argparse
import re
import shutil
import sys
from pathlib import Path

from i18n import L

HEADING_RE = re.compile(r"^(#{1,6})[ \t]+\S")
FENCE_RE = re.compile(r"^[ \t>]*(```|~~~)")
BLOCK_SPLIT_RE = re.compile(r"^@@@[ \t]*$", re.M)
FIX_RE = re.compile(r"^OLD:\n```\n(.*?)\n```\nNEW:\n```\n(.*?)\n```", re.S | re.M)
FIX_PLAIN_RE = re.compile(r"^OLD:\n(.*?)\nNEW:\n(.*)$", re.S | re.M)  # subagents sometimes omit the fences: OLD runs up to NEW, NEW runs to the end of the block


class DraftError(Exception):
    pass


def level(line: str) -> int:
    m = HEADING_RE.match(line)
    return len(m.group(1)) if m else 0


def section_end(lines: list[str], start: int) -> int:
    """Index where the section of heading line `start` ends (exclusive)."""
    lvl, fence = level(lines[start]), None
    for j in range(start + 1, len(lines)):
        m = FENCE_RE.match(lines[j])
        if m:
            fence = None if fence == m.group(1) else fence or m.group(1)
            continue
        if fence:
            continue
        lj = level(lines[j])
        if (lj and lj <= lvl) or (lvl >= 3 and lines[j].strip() == "---"):
            return j
    return len(lines)


def find_heading(lines: list[str], under: str, after: str | None) -> int:
    lo = 0
    if after:
        hits = [i for i, l in enumerate(lines) if l.rstrip() == after.rstrip()]
        if not hits:
            raise DraftError(L(f"AFTER 找不到：{after}", f"AFTER not found: {after}"))
        lo = hits[0] + 1
    hits = [i for i, l in enumerate(lines) if i >= lo and l.rstrip() == under.rstrip() and level(l)]
    if after:
        hits = hits[:1]
    if len(hits) != 1:
        raise DraftError(L(f"UNDER 出现 {len(hits)} 次：{under}", f"UNDER occurs {len(hits)} times: {under}"))
    return hits[0]


def parse(text: str) -> list[dict]:
    blocks = []
    for raw in BLOCK_SPLIT_RE.split(text.replace("\r\n", "\n")):
        lines = raw.strip("\n").split("\n")
        head = {}
        # Everything before the first @@ directive (blank lines, <!-- --> comments, subagent commentary, possibly multi-line) is ignored as preamble
        i = next((k for k, l in enumerate(lines) if l.startswith("@@ ")), len(lines))
        pre = "\n".join(lines[:i]).strip()
        if pre and not re.fullmatch(r"(<!--.*?-->\s*)+", pre, re.S):
            print(L(f"WARN 忽略指令前的文字：{pre[:60]!r}", f"WARN ignoring text before the directives: {pre[:60]!r}"), file=sys.stderr)
        if i == len(lines):
            continue
        while i < len(lines) and (lines[i].startswith("@@ ") or not lines[i].strip()):
            line = lines[i]
            if line.startswith("@@ "):
                key, _, val = line[3:].partition(":")
                key = key.strip().upper()
                if key == "FIX":
                    head["FIX"] = True
                    if val.strip():  # "@@ FIX: <path>" is the same as BANK + FIX
                        head["BANK"] = val.strip()
                elif key in ("BANK", "UNDER", "AFTER"):
                    head[key] = val.strip()
                else:
                    raise DraftError(L(f"未知指令：{line}", f"unknown directive: {line}"))
            i += 1
        body = "\n".join(lines[i:]).strip("\n")
        if not head:
            continue
        if head.get("FIX"):
            m = FIX_RE.search(body) or FIX_PLAIN_RE.search(body)
            if not m:
                raise DraftError(L(f"FIX 块缺少 OLD/NEW：{body[:80]!r}", f"FIX block lacks OLD/NEW: {body[:80]!r}"))
            head["OLD"], head["NEW"] = m.group(1), m.group(2)
        elif "UNDER" not in head:
            raise DraftError(L(f"块里既没有 UNDER 也没有 FIX：{raw.strip()[:80]!r}", f"block has neither UNDER nor FIX: {raw.strip()[:80]!r}"))
        else:
            head["BODY"] = body
        blocks.append(head)
    return blocks


def course_rel(bank: str, course: Path) -> str:
    bank = bank.strip().strip("`")
    for prefix in (f"Courses/{course.name}/", f"{course.name}/"):
        if bank.startswith(prefix):
            return bank[len(prefix):]
    return bank


def detect_note(course: Path) -> str:
    notes = sorted(p.name for p in course.glob("*_complete.md"))
    if len(notes) != 1:
        raise DraftError(L(f"主笔记不唯一（{notes}），请用 --note 指定", f"main note is not unique ({notes}); specify it with --note"))
    return notes[0]


class Vault:
    def __init__(self, course: Path):
        self.course, self.files, self.log = course, {}, []

    def text(self, rel: str) -> str:
        if rel not in self.files:
            path = self.course / rel
            if not path.exists():
                raise DraftError(L(f"目标文件不存在：{rel}", f"target file does not exist: {rel}"))
            raw = path.read_bytes().decode("utf-8")
            self.files[rel] = [raw.replace("\r\n", "\n"), "\r\n" in raw]
        return self.files[rel][0]

    def put(self, rel: str, text: str) -> None:
        self.files[rel][0] = text


def apply_blocks(vault: Vault, blocks: list[dict], note: str, source: str) -> None:
    last: dict[tuple, str] = {}
    for b in blocks:
        rel = course_rel(b["BANK"], vault.course) if b.get("BANK") else note
        text = vault.text(rel)
        if b.get("FIX"):
            n = text.count(b["OLD"])
            if n != 1:
                raise DraftError(L(f"{source}: FIX 原文在 {rel} 出现 {n} 次：{b['OLD'][:60]!r}",
                                 f"{source}: FIX text occurs {n} times in {rel}: {b['OLD'][:60]!r}"))
            vault.put(rel, text.replace(b["OLD"], b["NEW"]))
            vault.log.append(f"FIX    {rel}  {b['OLD'].splitlines()[0][:50]}")
            continue
        under, body = b["UNDER"], b["BODY"]
        lines = text.split("\n")
        if under.upper() == "END":
            while lines and not lines[-1].strip():
                lines.pop()
            lines += ["", body, ""]
        else:
            key = (rel, under, b.get("AFTER"))
            target = last.get(key, under)
            start = find_heading(lines, target, b.get("AFTER") if target == under else None)
            end = section_end(lines, start)
            while end > start + 1 and not lines[end - 1].strip():
                end -= 1
            lines[end:end] = ["", body] + ([""] if end < len(lines) and lines[end].strip() else [])
            lvl = level(under)
            same = [l for l in body.split("\n") if level(l) == lvl]
            if same:
                last[key] = same[-1]
        vault.put(rel, "\n".join(lines))
        vault.log.append(f"APPEND {rel}  ← {under[:50]}")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("course")
    ap.add_argument("drafts", nargs="*")
    ap.add_argument("--note")
    ap.add_argument("--new", action="append", default=[], metavar="DRAFT=DEST")
    ap.add_argument("--backup-dir")
    ap.add_argument("--write", action="store_true")
    a = ap.parse_args(argv)
    course = Path(a.course)
    if not course.is_dir():
        print(L(f"课程目录不存在：{course}", f"course directory does not exist: {course}"), file=sys.stderr)
        return 2
    if a.write and not a.backup_dir:
        print(L("--write 需要 --backup-dir", "--write requires --backup-dir"), file=sys.stderr)
        return 2
    vault = Vault(course)
    try:
        note = a.note or detect_note(course)
        new = []
        for spec in a.new:
            src, _, dst = spec.partition("=")
            if not dst or not Path(src).exists():
                raise DraftError(L(f"--new 参数不对：{spec}", f"bad --new argument: {spec}"))
            if (course / dst).exists():
                raise DraftError(L(f"新文件目标已存在：{dst}", f"new file target already exists: {dst}"))
            new.append((Path(src), dst))
        for d in a.drafts:
            apply_blocks(vault, parse(Path(d).read_text(encoding="utf-8")), note, d)
    except DraftError as e:
        print(f"ERROR {e}", file=sys.stderr)
        return 1
    for line in vault.log:
        print(line)
    for src, dst in new:
        print(f"NEW    {dst}  ← {src}")
    if not a.write:
        print(L(f"预演：{len(vault.log)} 处改动、{len(new)} 个新文件，未写入（加 --write 写入）",
                f"Dry run: {len(vault.log)} changes, {len(new)} new files, nothing written (add --write to write)"))
        return 0
    backup = Path(a.backup_dir)
    for rel, (text, crlf) in vault.files.items():
        b = backup / rel
        if not b.exists():
            b.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(course / rel, b)
        (course / rel).write_bytes((text.replace("\n", "\r\n") if crlf else text).encode("utf-8"))
    for src, dst in new:
        (course / dst).parent.mkdir(parents=True, exist_ok=True)
        (course / dst).write_bytes(src.read_text(encoding="utf-8").replace("\r\n", "\n").encode("utf-8"))
    print(L(f"已写入：{len(vault.files)} 个文件改动、{len(new)} 个新文件；备份在 {backup}",
            f"Written: {len(vault.files)} changed files, {len(new)} new files; backup in {backup}"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
