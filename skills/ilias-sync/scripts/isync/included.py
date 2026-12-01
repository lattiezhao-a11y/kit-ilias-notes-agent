"""Do not import an exercise PDF separately when its Lösung already contains it: decided by the share of pdftotext lines that match."""
import shutil
import subprocess
from pathlib import Path

from .i18n import L
from .names import name_key
from .plan import Entry

SOLUTION_WORDS = ("loesung", "losung", "solution", "solutions", "lsg", "musterloesung")
THRESHOLD = 0.85


def _lines(path: Path) -> list[str] | None:
    exe = shutil.which("pdftotext")
    if exe is None:
        return None
    try:
        r = subprocess.run([exe, "-q", str(path), "-"], capture_output=True, text=True, errors="replace", timeout=60)
    except subprocess.TimeoutExpired:
        return None
    lines = [" ".join(x.split()) for x in r.stdout.splitlines()]
    return [x for x in lines if x] if r.returncode == 0 else None


def solution_partner(e: Entry, entries: list[Entry]) -> Entry | None:
    k = name_key(e.item.m.name).split()
    if not k or set(k) & set(SOLUTION_WORDS):
        return None
    for o in entries:
        ok = name_key(o.item.m.name).split()
        if o is not e and len(ok) == len(k) + 1 and set(ok) - set(k) <= set(SOLUTION_WORDS) and ok[:len(k)] == k:
            return o
    return None


def drop_contained_tasks(entries: list[Entry], pferd_dir: Path) -> None:
    """Turn a newly added exercise PDF into ignored (status = ignored) when its Lösung already contains the exercise text."""
    for e in entries:
        if e.item.status != "new" or e.item.m.ext != ".pdf":
            continue
        partner = solution_partner(e, entries)
        if partner is None:
            continue
        task, sol = _lines(pferd_dir / e.item.m.mirror_path), _lines(pferd_dir / partner.item.m.mirror_path)
        if not task or sol is None:
            continue
        have = set(sol)
        ratio = sum(x in have for x in task) / len(task)
        if ratio >= THRESHOLD:
            e.status, e.dest = "ignored", None
            e.note = L(f"题目已包含在 {partner.item.m.name} 里（{ratio:.0%} 的行相同），不单独存", f"Exercise is already contained in {partner.item.m.name} ({ratio:.0%} of lines match), not stored separately")
