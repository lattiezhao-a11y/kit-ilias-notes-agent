#!/usr/bin/env python3
"""Compare the headings of two versions of a note (before/after consolidation): lists removed/renamed headings (which break links from other notes) and added headings.

Usage (standard library only):
    python3 heading_diff.py <backup before consolidation.md> <note after consolidation.md> [--json]

- Headings are compared as "level + text"; `#` lines inside code blocks are not headings; duplicate headings are
  compared by occurrence count.
- A removed heading that has exactly one matching new heading under the same parent at the same level is reported
  as "possible rename: old -> new".
- Exit code: 1 if any heading was removed/renamed, otherwise 0 (additions alone give 0).
"""
import argparse
import json
import re
import sys
from collections import Counter
from pathlib import Path

from i18n import L

HEADING_RE = re.compile(r"^(#{1,6})[ \t]+(.+?)[ \t]*#*[ \t]*$")
FENCE_RE = re.compile(r"^[ \t]*(```|~~~)")


def headings(text: str) -> list[tuple[int, str, str]]:
    """[(level, heading text, parent heading text)], skipping code blocks."""
    out, stack, fence = [], [], None
    for line in text.splitlines():
        m = FENCE_RE.match(line)
        if m:
            fence = None if fence == m.group(1) else fence or m.group(1)
            continue
        if fence:
            continue
        h = HEADING_RE.match(line)
        if not h:
            continue
        level, title = len(h.group(1)), h.group(2).strip()
        while stack and stack[-1][0] >= level:
            stack.pop()
        out.append((level, title, stack[-1][1] if stack else ""))
        stack.append((level, title))
    return out


def diff(old: str, new: str) -> dict:
    a, b = headings(old), headings(new)
    removed_c = Counter((lv, t) for lv, t, _ in a) - Counter((lv, t) for lv, t, _ in b)
    added_c = Counter((lv, t) for lv, t, _ in b) - Counter((lv, t) for lv, t, _ in a)
    parent_of = {}
    for lv, t, p in a + b:
        parent_of.setdefault((lv, t), p)
    removed = [{"level": lv, "title": t, "parent": parent_of[(lv, t)]} for (lv, t), n in removed_c.items()
               for _ in range(n)]
    added = [{"level": lv, "title": t, "parent": parent_of[(lv, t)]} for (lv, t), n in added_c.items()
             for _ in range(n)]
    renamed = []
    for r in list(removed):
        cands = [x for x in added if x["level"] == r["level"] and x["parent"] == r["parent"]]
        same_slot = [x for x in removed if x["level"] == r["level"] and x["parent"] == r["parent"]]
        if len(cands) == 1 and len(same_slot) == 1:
            renamed.append({"level": r["level"], "old": r["title"], "new": cands[0]["title"], "parent": r["parent"]})
            removed.remove(r)
            added.remove(cands[0])
    return {"removed": removed, "renamed": renamed, "added": added}


def render(d: dict) -> str:
    lines = []
    for r in d["removed"]:
        lines.append(L(f"🔴 删掉：{'#' * r['level']} {r['title']}", f"🔴 Removed: {'#' * r['level']} {r['title']}") + (
                L(f"（在「{r['parent']}」下）", f" (under \"{r['parent']}\")") if r["parent"] else ""))
    for r in d["renamed"]:
        lines.append(L(f"🔴 可能改名：{'#' * r['level']} {r['old']} → {r['new']}",
                       f"🔴 Possible rename: {'#' * r['level']} {r['old']} -> {r['new']}"))
    for r in d["added"]:
        lines.append(L(f"🟢 新增：{'#' * r['level']} {r['title']}", f"🟢 Added: {'#' * r['level']} {r['title']}") + (
                L(f"（在「{r['parent']}」下）", f" (under \"{r['parent']}\")") if r["parent"] else ""))
    lines.append(L(f"删掉 {len(d['removed'])}，可能改名 {len(d['renamed'])}，新增 {len(d['added'])}",
                  f"removed {len(d['removed'])}, possibly renamed {len(d['renamed'])}, added {len(d['added'])}"))
    return "\n".join(lines)


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=L("对比整合前后笔记的标题", "Compare the headings of the note before and after consolidation"))
    p.add_argument("old")
    p.add_argument("new")
    p.add_argument("--json", action="store_true")
    args = p.parse_args(argv)
    try:
        d = diff(Path(args.old).read_text(encoding="utf-8"), Path(args.new).read_text(encoding="utf-8"))
    except OSError as e:
        print(e, file=sys.stderr)
        return 2
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    print(json.dumps(d, ensure_ascii=False, indent=1) if args.json else render(d))
    return 1 if d["removed"] or d["renamed"] else 0


if __name__ == "__main__":
    sys.exit(main())
