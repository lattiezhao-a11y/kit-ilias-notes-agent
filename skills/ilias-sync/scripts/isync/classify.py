"""Decide where new files go and what they are called."""
import re
import unicodedata
from pathlib import Path, PurePosixPath

from .config import ConfigError, Course, Source
from .i18n import L
from .layout import Layout, fold
from .names import safe_filename
from .scan import MFile

REGEX_KEYS = ("uebung_regex", "lecture_regex", "carrier_regex", "review_regex")


def classify_rules(settings: dict) -> dict:
    c = settings.get("classify")
    if not isinstance(c, dict):
        raise ConfigError(L("settings.toml：缺少 [classify] 表", "settings.toml: [classify] table is missing"))
    out = {}
    for k in REGEX_KEYS:
        v = c.get(k)
        if not isinstance(v, str) or not v:
            raise ConfigError(L(f"settings.toml：[classify].{k} = {v!r}，应为非空正则字符串",
                                f"settings.toml: [classify].{k} = {v!r}, expected a non-empty regex string"))
        try:
            out[k] = re.compile(v, re.I)
        except re.error as e:
            raise ConfigError(L(f"settings.toml：[classify].{k} 无法编译：{e}", f"settings.toml: [classify].{k} does not compile: {e}")) from None
    fb = c.get("filename_fallback")
    if type(fb) is not bool:
        raise ConfigError(L(f"settings.toml：[classify].filename_fallback = {fb!r}，应为 true/false",
                            f"settings.toml: [classify].filename_fallback = {fb!r}, expected true or false"))
    out["filename_fallback"] = c["filename_fallback"]
    return out


def _seg_kind(seg: str, r: dict) -> str | None:
    u, lec, car = (r[k].search(seg) for k in ("uebung_regex", "lecture_regex", "carrier_regex"))
    if u and lec:
        return "conflict"
    if u:
        return "U"
    return "V" if lec or car else None


def classify(m: MFile, source: Source, r: dict) -> tuple[str, str]:
    """Return (Vorlesung|Uebung|_neu, reason)."""
    path = unicodedata.normalize("NFC", m.ilias_path)
    hu = any(re.search(p, path, re.I) for p in source.uebung_patterns)
    hv = any(re.search(p, path, re.I) for p in source.vorlesung_patterns)
    if hu and hv:
        return "_neu", L("课程表覆盖规则冲突", "course table override rules conflict")
    if hu or hv:
        return ("Uebung" if hu else "Vorlesung"), L("课程表覆盖规则", "course table override rule")
    if source.default_category:
        return source.default_category, L("来源默认类别", "source default category")
    parts = PurePosixPath(path).parts
    dirs, fname = parts[:-1], parts[-1]
    hit = next((s for s in (*dirs, fname) if r["review_regex"].search(s)), None)
    if hit is not None:
        return "_neu", L(f"考试类文件夹/文件名「{hit}」", f"exam-type folder/file name \"{hit}\"")
    for d in reversed(dirs):
        kind = _seg_kind(d, r)
        if kind == "U":
            return "Uebung", L(f"文件夹名「{d}」", f"folder name \"{d}\"")
        if kind == "V":
            return "Vorlesung", L(f"文件夹名「{d}」", f"folder name \"{d}\"")
        if kind == "conflict":
            return "_neu", L(f"文件夹名「{d}」含义冲突", f"folder name \"{d}\" is ambiguous")
    if r["filename_fallback"] and r["uebung_regex"].search(fname):
        return "Uebung", L("文件名兜底", "file name fallback")
    return "Vorlesung", L("默认", "default")


def source_of(course: Course, m: MFile) -> Source:
    return next(s for s in course.sources if s.dir == m.source_dir)


def _with_suffix(name: str, n: int) -> str:
    p = PurePosixPath(name)
    return safe_filename(f"{p.stem}-{n}{p.suffix}")


def place(planned: list[tuple[MFile, str]], layout: Layout) -> dict[str, tuple[str, str, str]]:
    """Choose targets for files to copy: {mirror_path: (category, target path relative to the course folder, note)}. Names are compared case-insensitively and never collide."""
    disk: dict[str, set[str]] = {}
    plan: dict[str, set[str]] = {}

    def on_disk(d: str) -> set[str]:
        if d not in disk:
            p = layout.root / d
            disk[d] = {fold(e.name) for e in p.iterdir()} if p.is_dir() else set()
        return disk[d]

    out = {}
    for m, cat in sorted(planned, key=lambda x: x[0].mirror_path):
        parent = PurePosixPath(m.ilias_path).parent.name or m.source_dir
        d = layout.neu if cat == "_neu" else layout.dirs[cat]
        name, note = safe_filename(m.name), ""
        if cat != "_neu" and fold(name) in on_disk(d):
            cat, d, note = "_neu", layout.neu, L("目标目录已有同名不同内容的文件", "target folder already has a file with the same name but different content")
            name = safe_filename(f"{parent}__{m.name}")
        elif fold(name) in plan.setdefault(d, set()):
            name, note = safe_filename(f"{parent}__{m.name}"), L("与本次计划内文件重名，已加前缀", "same name as another file in this plan, prefix added")
        base, n = name, 2
        while fold(name) in on_disk(d) | plan.setdefault(d, set()):
            name, n = _with_suffix(base, n), n + 1
        plan[d].add(fold(name))
        out[m.mirror_path] = (cat, (Path(d) / name).as_posix(), note)
    return out
