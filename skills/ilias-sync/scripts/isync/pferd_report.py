"""Read the PFERD .report: discover titles, Favoriten detection, and per-course known snapshots."""
import json
import re
from pathlib import Path, PurePath

from .i18n import L
from .config import Course
from .pferd_cfg import write_private

LIST_KEYS = ("found", "known", "encountered_warnings", "encountered_errors")
FILE_ENTRY_RE = re.compile(r"\.[A-Za-z][A-Za-z0-9]{1,4}$")
DEDUP_STEM_RE = re.compile(r"^(?P<base>.+)(?P<sep>[ _])[1-9]\d*$")


class ReportError(Exception):
    """.report is missing or malformed: treated as a fetch failure."""


def load_report(path: Path) -> dict:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise ReportError(L(f"PFERD 报告不存在：{path}", f"PFERD report does not exist: {path}")) from None
    except (json.JSONDecodeError, UnicodeDecodeError) as e:
        raise ReportError(L(f"PFERD 报告不是合法 JSON：{path}：{e}", f"PFERD report is not valid JSON: {path}: {e}")) from None
    if not isinstance(data, dict):
        raise ReportError(L(f"PFERD 报告根节点不是对象：{path}", f"PFERD report root is not an object: {path}"))
    for k in LIST_KEYS:
        v = data.get(k)
        if not isinstance(v, list) or not all(isinstance(x, str) for x in v):
            raise ReportError(L(f"PFERD 报告字段 {k} 缺失或不是字符串列表：{path}", f"PFERD report field {k} is missing or not a list of strings: {path}"))
    return data


def top_titles(report: dict) -> list[str]:
    dirs = {p.split("/", 1)[0] for p in report["found"] if "/" in p}
    firsts = {p.split("/", 1)[0] for p in report["found"]}
    return sorted(t for t in firsts
                  if t not in ("", ".") and (t in dirs or not FILE_ENTRY_RE.search(t)))


def dedup_original(title: str) -> str | None:
    p = PurePath(title)
    m = DEDUP_STEM_RE.match(p.stem)
    if not m:
        return None
    base = m.group("base") + p.suffix
    sep = " " if " " in PurePath(base).stem else "_"
    return base if sep == m.group("sep") else None


def dedup_warnings(titles: list[str]) -> list[str]:
    present = set(titles)
    out = []
    for t in titles:
        base = dedup_original(t)
        if base is not None and base in present:
            out.append(L(f"Favoriten 里有同名条目：「{base}」与「{t}」（PFERD 改名产生，后缀不代表新旧）", f"Favoriten has entries with the same name: \"{base}\" and \"{t}\" (created by PFERD renaming; the suffix does not show which is newer)"))
    return out


def missing_sources(course: Course, found_titles: set[str]) -> list[str]:
    return [s.dir for s in course.sources if s.title not in found_titles]


def split_known(report: dict, semester: str, courses: list[Course]) -> dict[str, list[str]]:
    out = {c.key: [] for c in courses}
    for path in sorted(report["known"]):
        parts = path.split("/")
        if len(parts) > 3 and parts[0] == semester and parts[1] in out:
            out[parts[1]].append(path)
    return out


def snapshot_path(mirror: Path, semester: str, key: str) -> Path:
    return mirror / "state" / "known" / f"{semester}__{key}.json"


def write_snapshots(mirror: Path, semester: str, courses: list[Course], report: dict,
                    run_id: str, fetched_at: str) -> None:
    titles = set(top_titles(report))
    files = split_known(report, semester, courses)
    for c in courses:
        snap = {"schema": 1, "run_id": run_id, "fetched_at": fetched_at,
                "pferd_warnings": len(report["encountered_warnings"]),
                "found_titles": sorted(titles & {s.title for s in c.sources}),
                "files": files[c.key]}
        write_private(snapshot_path(mirror, semester, c.key), json.dumps(snap, ensure_ascii=False, indent=1))


def load_snapshot(mirror: Path, semester: str, key: str) -> dict | None:
    p = snapshot_path(mirror, semester, key)
    if not p.exists():
        return None
    try:
        snap = json.loads(p.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, UnicodeDecodeError) as e:
        raise ReportError(L(f"known 快照损坏：{p}：{e}", f"known snapshot is corrupt: {p}: {e}")) from None
    if not _snapshot_ok(snap):
        raise ReportError(L(f"known 快照格式不符：{p}", f"known snapshot has the wrong format: {p}"))
    return snap


def _str_list(v) -> bool:
    return isinstance(v, list) and all(isinstance(x, str) for x in v)


def _snapshot_ok(snap) -> bool:
    return (isinstance(snap, dict) and type(snap.get("schema")) is int and snap["schema"] == 1
            and isinstance(snap.get("run_id"), str) and isinstance(snap.get("fetched_at"), str)
            and type(snap.get("pferd_warnings")) is int and snap["pferd_warnings"] >= 0
            and _str_list(snap.get("files")) and _str_list(snap.get("found_titles")))
