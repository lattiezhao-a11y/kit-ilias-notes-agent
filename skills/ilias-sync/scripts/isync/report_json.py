"""JSON report: entries, mutually exclusive counts, course metadata, and writing the report files."""
import os
import tempfile
from pathlib import Path

from .i18n import L
from .plan import CoursePlan, Entry

COUNT_KEYS = ("identical", "duplicate", "new", "new_neu", "updated", "suspect_update", "conflict_local_modified",
              "local_modified", "dismissed", "skipped_ext", "ignored", "error")


def count_key(e: Entry) -> str:
    if e.status == "new":
        return "new_neu" if e.category == "_neu" else "new"
    return e.status


def counts(cp: CoursePlan) -> dict:
    c = dict.fromkeys(COUNT_KEYS, 0)
    for e in cp.entries:
        c[count_key(e)] += 1
    c["remote_gone"] = len(cp.remote_gone or [])
    return c


def projected(cp: CoursePlan) -> dict:
    """In dry-run, the \"expected after apply\" numbers: new and updated entries that count in the manifest statistics (not _neu)."""
    return {"new": sum(e.status == "new" and e.category != "_neu" for e in cp.entries),
            "changed": sum(e.status == "updated" for e in cp.entries)}


def _vault_path(cp: CoursePlan, rel: str | None) -> str | None:
    return None if rel is None else f"Courses/{cp.course.local_folder}/{rel}"


def item_json(cp: CoursePlan, e: Entry) -> dict:
    it, m = e.item, e.item.m
    match = None
    if it.kind or it.target:
        match = {"kind": it.kind, "local_path": _vault_path(cp, it.target.rel_path) if it.target else None,
                 "old_sha256": it.target.sha256 if it.target else None}
    return {"status": e.status, "planned_status": it.status, "applied": e.applied, "mirror_path": m.mirror_path,
            "source_dir": m.source_dir, "ilias_path": m.ilias_path, "sha256": m.sha256, "size": m.size,
            "match": match, "dest_path": _vault_path(cp, e.dest), "category": e.category, "backup_path": e.backup,
            "txt_removed": e.txt_removed, "txt_kept": e.txt_kept, "text_changed": e.text_changed,
            "reason": L("；", "; ").join(x for x in (it.reason, e.note) if x), "error": e.error, "duplicate_of": it.of,
            "candidates": [_vault_path(cp, c.rel_path) for c in it.candidates]}


def course_json(cp: CoursePlan, notes: dict, verbose: bool) -> dict:
    lay = cp.layout
    snap = cp.snapshot
    return {"key": cp.course.key, "local_folder": cp.course.local_folder, "effective_mode": cp.effective_mode,
            "downgraded_reason": cp.downgraded_reason, "found_in_favorites": not cp.missing_sources,
            "missing_sources": cp.missing_sources,
            "layout": None if lay is None else {**lay.dirs, "to_create": lay.to_create, "extra": lay.extra,
                                                "neu": lay.neu, "ambiguous": lay.ambiguous},
            "known_snapshot": None if snap is None else {"run_id": snap["run_id"], "warnings": snap["pferd_warnings"],
                                                          "files": len(snap["files"])},
            "edition": cp.edition, "counts": counts(cp),
            "items": [item_json(cp, e) for e in cp.entries if verbose or e.status != "identical"],
            "remote_gone": cp.remote_gone, "notes_status": notes, "warnings": cp.warnings}


def report_json(run: dict, plans: list[CoursePlan], notes: dict[str, dict], verbose: bool) -> dict:
    """run: run_id, mode, semester, started_at, finished_at, fetch (top-level fields)."""
    return {"schema": 1, **run, "courses": [course_json(cp, notes[cp.course.key], verbose) for cp in plans]}


def write_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(text)
        os.chmod(tmp, 0o644)
        os.replace(tmp, path)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise
