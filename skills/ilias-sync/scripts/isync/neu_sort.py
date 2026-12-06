"""After a sync, sort the new files that landed in `_neu/` by rule. Files are only moved, never deleted.

Rules (in order, first match wins):
1. Byte-identical (sha256) to an existing PDF of any course in the vault -> `<archive>/ilias_duplicates/<course>/`;
   later syncs record it as dismissed and do not import it again.
2. File name looks like a grade or score table (Notenskala, Notenspiegel, Ergebnisse, Punkteliste...) ->
   `<archive>/ilias_not_study_material/<course>/`.
3. ILIAS path or file name is an exam or its solution (settings.classify.review_regex) -> the course's Altklausur
   folder (per course layout).
4. Anything else stays in `_neu/` and is listed in the report for the user to decide.
An existing file with the same name at the target is never overwritten; the file stays in `_neu/`.
Every move is appended to `<archive>/_neu_sorted_<date>.tsv`.
"""
import datetime
import hashlib
import re
import shutil
from pathlib import Path

from .i18n import L

GRADES_RE = re.compile(r"(notenskala|notenspiegel|noten[-_ ]?verteilung|ergebnis|punkteliste|grades|grading|klausureinsicht)",
                       re.I)
SKIP_DIRS = {"_neu", "_md", "_txt"}


def _sha(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def vault_index(courses_dir: Path) -> dict[int, list[Path]]:
    """Existing PDFs grouped by file size (compare sizes first; hash only when sizes match)."""
    idx: dict[int, list[Path]] = {}
    for p in courses_dir.rglob("*"):
        if p.is_file() and p.suffix.lower() == ".pdf" and not (SKIP_DIRS & set(p.parts)) \
                and not any(part.startswith(".") for part in p.parts):
            idx.setdefault(p.stat().st_size, []).append(p)
    return idx


def find_duplicate(f: Path, sha: str, idx: dict[int, list[Path]]) -> Path | None:
    for p in idx.get(f.stat().st_size, []):
        if p != f and _sha(p) == sha:
            return p
    return None


def sort_neu(vault: Path, report: dict, archive_dir: str, review_regex: str,
             today: datetime.date | None = None) -> list[dict]:
    today = today or datetime.date.today()
    review = re.compile(review_regex, re.I)
    archive_root = (vault / archive_dir).parent
    idx = None
    moves = []
    for c in report.get("courses", []):
        if c.get("effective_mode") != "apply":
            continue
        folder = c["local_folder"]
        alt = (c.get("layout") or {}).get("Altklausur") or "Altklausur/Original"
        for it in c.get("items", []):
            dest = it.get("dest_path") or ""
            if it.get("status") != "new" or it.get("category") != "_neu" or "/_neu/" not in dest:
                continue
            f = vault / dest
            if not f.exists():
                continue
            name = f.name
            if idx is None:
                idx = vault_index(vault / "Courses")
            dup = find_duplicate(f, it.get("sha256") or _sha(f), idx)
            if dup:
                target, rule = archive_root / L("ilias_重复", "ilias_duplicates") / folder / name, \
                    L(f"与已有文件相同：{dup.relative_to(vault).as_posix()}", f"same as existing file: {dup.relative_to(vault).as_posix()}")
            elif GRADES_RE.search(name):
                target, rule = archive_root / L("ilias_非学习资料", "ilias_not_study_material") / folder / name, L("成绩/分数表", "grade/score table")
            elif review.search(it.get("ilias_path") or "") or review.search(name):
                target, rule = vault / "Courses" / folder / alt / name, L("考卷/解答", "exam/solution")
            else:
                moves.append({"course": folder, "file": name, "to": None, "rule": L("判断不了，留在 _neu", "cannot tell, stays in _neu")})
                continue
            if target.exists():
                moves.append({"course": folder, "file": name, "to": None, "rule": L(f"目标已有同名文件（{rule}），留在 _neu", f"target already has a file with the same name ({rule}), stays in _neu")})
                continue
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(f), target)
            moves.append({"course": folder, "file": name, "to": target.relative_to(vault).as_posix(), "rule": rule,
                          "from": dest})
    done = [m for m in moves if m["to"]]
    if done:
        log = archive_root / f"{L('_neu归类记录_', '_neu_sorted_')}{today.isoformat()}.tsv"
        with open(log, "a", encoding="utf-8") as fh:
            for m in done:
                fh.write(f"{m['from']}\t{m['to']}\t{m['rule']}\n")
    for c in report.get("courses", []):  # remove _neu folders left empty after sorting (empty folders only)
        d = vault / "Courses" / c["local_folder"] / "_neu"
        if d.is_dir() and not any(d.iterdir()):
            d.rmdir()
    return moves


def render(moves: list[dict]) -> str:
    if not moves:
        return ""
    lines = ["", L("## 🗂️ `_neu` 自动归类", "## 🗂️ `_neu` auto-sorting"), "",
             L("| 课程 | 文件 | 去向 | 依据 |", "| Course | File | Destination | Reason |"), "| --- | --- | --- | --- |"]
    for m in moves:
        lines.append(f"| {m['course']} | `{m['file']}` | {('`' + m['to'] + '`') if m['to'] else L('留在 `_neu`', 'stays in `_neu`')} | {m['rule']} |")
    return "\n".join(lines) + "\n"
