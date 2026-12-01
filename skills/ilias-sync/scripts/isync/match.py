"""Matching state machine, steps 0-3: filtering, duplicates inside the mirror, identical content, identical to archive, provenance."""
import re
from collections.abc import Callable
from dataclasses import dataclass, field

from .config import ConfigError, Course
from .i18n import L
from .names import name_key
from .scan import LFile, MFile

EXT_RE = re.compile(r"\.[a-z0-9]+")


@dataclass
class Item:
    m: MFile
    status: str
    kind: str | None = None
    target: LFile | None = None
    candidates: list[LFile] = field(default_factory=list)
    reason: str = ""
    of: str | None = None


@dataclass
class Early:
    items: list[Item]
    rest: list[MFile]
    claimed: set[str]


def import_rules(settings: dict) -> tuple[set[str], set[str], list[re.Pattern]]:
    imp = settings.get("import")
    if not isinstance(imp, dict):
        raise ConfigError(L("settings.toml：缺少 [import] 表", "settings.toml: [import] table is missing"))
    exts = {}
    for key in ("auto_ext", "ignore_ext"):
        v = imp.get(key)
        if not isinstance(v, list) or not all(isinstance(e, str) and EXT_RE.fullmatch(e) for e in v):
            raise ConfigError(L(f"settings.toml：[import].{key} = {v!r}，应为小写扩展名列表，如 [\".pdf\"]",
                                f"settings.toml: [import].{key} = {v!r}, expected a list of lowercase extensions, e.g. [\".pdf\"]"))
        exts[key] = set(v)
    if not exts["auto_ext"] or exts["auto_ext"] & exts["ignore_ext"]:
        raise ConfigError(L("settings.toml：[import].auto_ext 不能为空，也不能与 ignore_ext 重叠",
                            "settings.toml: [import].auto_ext must not be empty or overlap with ignore_ext"))
    return exts["auto_ext"], exts["ignore_ext"], compile_patterns("settings.toml [import].ignore_patterns",
                                                                  imp.get("ignore_patterns"))


def compile_patterns(where: str, pats) -> list[re.Pattern]:
    if not isinstance(pats, list) or not all(isinstance(p, str) and p for p in pats):
        raise ConfigError(L(f"{where} = {pats!r}，应为非空正则字符串组成的列表", f"{where} = {pats!r}, expected a list of non-empty regex strings"))
    try:
        return [re.compile(p, re.I) for p in pats]
    except re.error as e:
        raise ConfigError(L(f"{where}：正则无法编译：{e}", f"{where}: regex does not compile: {e}")) from None


def _filter(ms: list[MFile], course: Course, settings: dict) -> tuple[list[Item], list[MFile]]:
    auto, noise, global_pats = import_rules(settings)
    per_src = {s.dir: compile_patterns(L(f"课程 {course.key} 来源 {s.dir} 的 ignore_patterns", f"ignore_patterns of course {course.key} source {s.dir}"),
                                 s.ignore_patterns)
               for s in course.sources}
    items, rest = [], []
    for m in ms:
        hit = next((p.pattern for p in global_pats + per_src.get(m.source_dir, []) if p.search(m.ilias_path)), None)
        if hit is not None:
            items.append(Item(m, "ignored", reason=L(f"命中忽略规则 {hit}", f"matched ignore rule {hit}")))
        elif m.ext in noise:
            items.append(Item(m, "ignored", reason=L("噪声扩展名（只计数）", "noise extension (counted only)")))
        elif m.ext not in auto:
            items.append(Item(m, "skipped_ext", reason=L("非 PDF，不自动导入", "not a PDF, not imported automatically")))
        else:
            rest.append(m)
    return items, rest


def pick_identical_target(m: MFile, ls: list[LFile], mcat: Callable[[MFile], str]) -> LFile:
    k, cat = name_key(m.name), mcat(m)
    return min(ls, key=lambda lf: (name_key(lf.name) != k, lf.category != cat, lf.rel_path))


def match_early(ms: list[MFile], ls: list[LFile], archive: set[str], state: dict, course: Course,
                settings: dict, mcat: Callable[[MFile], str], local_prefix: str, reimport: bool = False) -> Early:
    """Steps 0-3. local_prefix is the prefix of local_path in state (e.g. Courses/Algo). Pure function, writes no state."""
    local_prefix = local_prefix.rstrip("/") + "/"
    ms = sorted(ms, key=lambda m: m.mirror_path)
    ls = sorted(ls, key=lambda lf: lf.rel_path)
    items, pool = _filter(ms, course, settings)
    rest, seen = [], {}
    for m in pool:
        if m.sha256 in seen:
            items.append(Item(m, "duplicate", kind="mirror_duplicate", of=seen[m.sha256], reason=L("镜像内与另一文件内容相同", "same content as another file in the mirror")))
        else:
            seen[m.sha256] = m.mirror_path
            rest.append(m)
    by_sha, by_rel = {}, {lf.rel_path: lf for lf in ls}
    for lf in ls:
        by_sha.setdefault(lf.sha256, []).append(lf)
    claimed: set[str] = set()
    prov = state.get("provenance", {})
    left = []
    for m in rest:
        if m.sha256 in by_sha:
            items.append(Item(m, "identical", target=pick_identical_target(m, by_sha[m.sha256], mcat),
                              reason=L("本地已有相同内容", "local file with the same content already exists")))
        elif m.sha256 in archive:
            items.append(Item(m, "suspect_update", kind="archive", reason=L("与归档旧版内容相同（远端回退？）", "same content as an archived old version (remote rolled back?)")))
        else:
            left.append(m)
    final = []
    for m in left:
        p = prov.get(m.mirror_path)
        rel = p["local_path"][len(local_prefix):] if p and p["local_path"].startswith(local_prefix) else None
        lf = by_rel.get(rel) if rel is not None else None
        if p is None:
            final.append(m)
        elif m.sha256 == p["sha256"] and lf is not None and lf.rel_path not in claimed:
            claimed.add(lf.rel_path)
            items.append(Item(m, "local_modified", kind="provenance", target=lf, reason=L("本地已改（如批注），远端未变", "modified locally (e.g. annotated), remote unchanged")))
        elif m.sha256 == p["sha256"] and lf is None and not reimport:
            items.append(Item(m, "dismissed", kind="provenance", reason=L("本地已删除/移走，远端未变", "deleted or moved locally, remote unchanged")))
        elif m.sha256 != p["sha256"] and lf is not None and lf.rel_path not in claimed:
            claimed.add(lf.rel_path)
            same = lf.sha256 == p["sha256"]
            items.append(Item(m, "updated" if same else "conflict_local_modified", kind="provenance", target=lf,
                              reason=L("来源记录：远端更新", "provenance: remote updated") if same
                              else L("本地改过且远端也更新", "modified locally and updated remotely")))
        else:
            final.append(m)
    return Early(items, final, claimed)
