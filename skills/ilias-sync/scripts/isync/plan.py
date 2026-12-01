"""Plan and protection rules: final mode per course, bulk-update protection, destination and target path, remote-gone hints."""
from dataclasses import dataclass, field

from .i18n import L
from .classify import classify, place, source_of
from .config import Course, setting_num
from .layout import Layout
from .match import Item

COPY_STATUSES = ("new", "suspect_update", "conflict_local_modified")


@dataclass
class Entry:
    item: Item
    category: str | None = None
    dest: str | None = None
    note: str = ""
    status: str = ""
    applied: bool = False
    backup: str | None = None
    txt_removed: list[str] = field(default_factory=list)
    txt_kept: list[str] = field(default_factory=list)
    text_changed: bool | None = None
    error: str | None = None

    def __post_init__(self):
        self.status = self.status or self.item.status


@dataclass
class CoursePlan:
    course: Course
    layout: Layout | None
    entries: list[Entry] = field(default_factory=list)
    effective_mode: str = "dry-run"
    downgraded_reason: str | None = None
    missing_sources: list[str] = field(default_factory=list)
    remote_gone: list[str] | None = None
    snapshot: dict | None = None
    edition: dict | None = None
    warnings: list[str] = field(default_factory=list)


def guard_settings(settings: dict) -> dict:
    return {"max": setting_num(settings, "guard", "bulk_update_max", 0, 1000, integer=True),
            "min": setting_num(settings, "guard", "bulk_update_min", 1, 1000, integer=True),
            "ratio": setting_num(settings, "guard", "bulk_update_ratio", 0, 1)}


def bulk_triggered(items: list[Item], g: dict) -> bool:
    u = sum(i.status == "updated" for i in items)
    t = u + sum(i.status == "identical" for i in items)
    return u > g["max"] or (u >= g["min"] and t > 0 and u / t > g["ratio"])


def effective_mode(course: Course, *, cli_dry_run: bool, fetch_ok: bool, has_snapshot: bool, missing: list[str],
                   folder_exists: bool, ambiguous: bool, bulk: bool, confirmed: bool) -> tuple[str, str | None]:
    checks = [(cli_dry_run, "cli_dry_run"), (course.mode == "dry-run", "course_dry_run"),
              (not fetch_ok, "fetch_failed"), (not has_snapshot, "no_known_snapshot"),
              (bool(missing), "not_in_favorites"), (not folder_exists, "local_folder_missing"),
              (ambiguous, "layout_ambiguous"), (bulk and not confirmed, "bulk_update_guard")]
    return next((("dry-run", reason) for hit, reason in checks if hit), ("apply", None))


def build_entries(items: list[Item], course: Course, layout: Layout, rules: dict) -> list[Entry]:
    """Give each match result a category and target path (relative to the course folder); files to copy go through place() so names never collide."""
    entries, to_place, by_path = [], [], {}
    for it in items:
        e = Entry(it)
        if it.status in ("updated", "identical", "local_modified") and it.target is not None:
            e.category, e.dest = it.target.category, it.target.rel_path
        elif it.status == "new":
            e.category, e.note = classify(it.m, source_of(course, it.m), rules)
            to_place.append((it.m, e.category))
        elif it.status in COPY_STATUSES:
            e.category = "_neu"
            to_place.append((it.m, "_neu"))
        entries.append(e)
        by_path[it.m.mirror_path] = e
    for mp, (cat, dest, note) in place(to_place, layout).items():
        e = by_path[mp]
        e.category, e.dest = cat, dest
        e.note = L("；", "; ").join(x for x in (e.note, note) if x)
    return entries


def remote_gone(gone: list[str], snapshot: dict | None) -> list[str] | None:
    """When the snapshot has PFERD warnings the remote listing may be incomplete: return None meaning \"cannot tell\"."""
    if snapshot is None or snapshot["pferd_warnings"] > 0:
        return None
    return sorted(gone)
