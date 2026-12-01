#!/usr/bin/env python3
"""Compare an old and a new version of the same PDF; list pages that changed or were added in the new version and old pages that were removed.

Usage:
    python3 pdf_page_diff.py <old.pdf> <new.pdf> [--json]

Text is extracted page by page with the system pdftotext. Before comparing, header/footer lines that repeat on
(almost) every page (page numbers, dates, lecturer/course lines) are removed and all digits are treated as the same
symbol, so "only the date or the total page count changed" does not count as a change. If no text can be extracted,
the output says the files cannot be compared.
"""
import argparse
import difflib
import json
import re
import shutil
import subprocess
import sys
from collections import Counter

from i18n import L

DIGITS = re.compile(r"\d+")


def pages(path: str) -> list[list[str]] | None:
    exe = shutil.which("pdftotext")
    if exe is None:
        return None
    r = subprocess.run([exe, "-q", "-layout", path, "-"], capture_output=True, text=True, errors="replace", timeout=120)
    if r.returncode != 0:
        return None
    out = [[" ".join(x.split()) for x in pg.splitlines() if x.strip()] for pg in r.stdout.split("\f")]
    while out and not out[-1]:
        out.pop()
    return out


def strip_furniture(pgs: list[list[str]]) -> list[str]:
    """Drop lines that are equal after masking digits and appear on >=50% of the pages (only with at least 4 pages); return the normalised text of each page."""
    masked = [[DIGITS.sub("#", x) for x in pg] for pg in pgs]
    common = Counter(x for pg in masked for x in set(pg))
    furniture = {x for x, n in common.items() if len(pgs) >= 4 and n >= len(pgs) / 2}
    return ["\n".join(x for x in pg if x not in furniture) for pg in masked]


def compare(old_path: str, new_path: str) -> dict:
    old, new = pages(old_path), pages(new_path)
    if not old or not new:
        return {"comparable": False, "reason": L("无法抽取文本（pdftotext 缺失、扫描件、加密或损坏）", "cannot extract text (pdftotext missing, scanned, encrypted or corrupt)")}
    a, b = strip_furniture(old), strip_furniture(new)
    if sum(1 for x in b if not x.strip()) > 0.8 * len(b):
        return {"comparable": False, "reason": L("新版大部分页没有文本层", "most pages of the new version have no text layer")}
    changed, inserted, deleted = [], [], []
    sm = difflib.SequenceMatcher(None, a, b, autojunk=False)
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag == "replace":
            for k in range(max(i2 - i1, j2 - j1)):
                if j1 + k < j2 and i1 + k < i2:
                    diff = [x for x in difflib.unified_diff(a[i1 + k].splitlines(), b[j1 + k].splitlines(), lineterm="", n=0)
                            if x[:1] in "+-" and not x.startswith(("+++", "---"))]
                    changed.append({"new_page": j1 + k + 1, "old_page": i1 + k + 1, "diff": diff[:12]})
                elif j1 + k < j2:
                    inserted.append({"new_page": j1 + k + 1, "text": b[j1 + k].splitlines()[:6]})
                else:
                    deleted.append({"old_page": i1 + k + 1, "text": a[i1 + k].splitlines()[:6]})
        elif tag == "insert":
            inserted += [{"new_page": j + 1, "text": b[j].splitlines()[:6]} for j in range(j1, j2)]
        elif tag == "delete":
            deleted += [{"old_page": i + 1, "text": a[i].splitlines()[:6]} for i in range(i1, i2)]
    return {"comparable": True, "old_pages": len(a), "new_pages": len(b), "text_identical": not (changed or inserted or deleted),
            "changed": changed, "inserted": inserted, "deleted": deleted}


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=L("比较同一 PDF 的旧版与新版，列出变化的页", "Compare an old and a new version of the same PDF and list the changed pages"))
    p.add_argument("old")
    p.add_argument("new")
    p.add_argument("--json", action="store_true")
    args = p.parse_args(argv)
    res = compare(args.old, args.new)
    if args.json:
        print(json.dumps(res, ensure_ascii=False, indent=1))
    elif not res["comparable"]:
        print(L(f"无法比较：{res['reason']}（回退为整份重读新版）", f"Cannot compare: {res['reason']} (fall back to re-reading the whole new version)"))
    elif res["text_identical"]:
        print(L("文本无变化（图片可能变了，属已知局限）", "No text changes (images may have changed; known limitation)"))
    else:
        print(L(f"旧 {res['old_pages']} 页 → 新 {res['new_pages']} 页；变化 {len(res['changed'])}、新增 {len(res['inserted'])}、删除 {len(res['deleted'])}",
                f"old {res['old_pages']} pages -> new {res['new_pages']} pages; changed {len(res['changed'])}, added {len(res['inserted'])}, deleted {len(res['deleted'])}"))
        for c in res["changed"]:
            print(L(f"- 新第 {c['new_page']} 页（旧第 {c['old_page']} 页）有改动：", f"- new page {c['new_page']} (old page {c['old_page']}) changed: ")
                  + " / ".join(c["diff"][:4]))
        for c in res["inserted"]:
            print(L(f"- 新增第 {c['new_page']} 页：", f"- added page {c['new_page']}: ") + " / ".join(c["text"][:3]))
        for c in res["deleted"]:
            print(L(f"- 删除旧第 {c['old_page']} 页：", f"- deleted old page {c['old_page']}: ") + " / ".join(c["text"][:3]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
