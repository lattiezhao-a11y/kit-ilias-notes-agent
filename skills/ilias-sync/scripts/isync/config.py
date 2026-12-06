"""Read and validate settings.toml, the local config and the course table."""
import math
import os
import re
import tomllib
from dataclasses import dataclass, field
from pathlib import Path

from . import paths
from .i18n import L

KEY_RE = re.compile(r"^[a-z0-9_-]+$")
SEMESTER_RE = re.compile(r"^(WS|SS)\d{4}$")
CATEGORIES = ("Vorlesung", "Uebung", "Altklausur")
CONTROL_RE = re.compile(r"[\x00-\x1f\x7f]")
LOCALCFG_EXAMPLE = 'username = "uxxxx"   # KIT u-Kürzel\n'


class ConfigError(Exception):
    """Config or course table is invalid: the caller exits with code 2, with no fetch and no report."""


@dataclass
class Source:
    title: str
    dir: str
    default_category: str | None = None
    uebung_patterns: list[str] = field(default_factory=list)
    vorlesung_patterns: list[str] = field(default_factory=list)
    ignore_patterns: list[str] = field(default_factory=list)


@dataclass
class Course:
    key: str
    aliases: list[str]
    local_folder: str
    enabled: bool
    mode: str
    sources: list[Source]
    complete_md: str | None = None
    dirs: dict = field(default_factory=dict)
    note_language: str | None = None   # language the notes of this course are written in; None = global setting


@dataclass
class Config:
    vault: Path
    root: Path
    settings: dict
    semester: str
    courses: list[Course]
    username: str | None
    mirror: Path
    pferd_bin: Path


LINK_STYLES = ("markdown", "obsidian")


def link_style(settings: dict) -> str:
    """How links are written in notes and reports: "markdown" (standard, default) or "obsidian" ([[wikilinks]])."""
    v = settings.get("link_style", "markdown")
    if v not in LINK_STYLES:
        raise ConfigError(L(f"settings.toml：link_style = {v!r} 只能是 \"markdown\" 或 \"obsidian\"",
                            f"settings.toml: link_style = {v!r} must be \"markdown\" or \"obsidian\""))
    return v


def _full(rx: re.Pattern, v) -> bool:
    return isinstance(v, str) and rx.fullmatch(v) is not None


def setting(settings: dict, section: str, key: str, typ):
    v = settings.get(section, {}).get(key) if isinstance(settings.get(section), dict) else None
    if not isinstance(v, typ):
        name = L(" 或 ", " or ").join(t.__name__ for t in typ) if isinstance(typ, tuple) else typ.__name__
        raise ConfigError(L(f"settings.toml：缺少或类型错误 [{section}].{key}（应为 {name}）",
                            f"settings.toml: [{section}].{key} is missing or has the wrong type (expected {name})"))
    return v


def setting_num(settings: dict, section: str, key: str, lo: float, hi: float, integer: bool = False):
    v = settings.get(section, {}).get(key) if isinstance(settings.get(section), dict) else None
    types = (int,) if integer else (int, float)
    if type(v) not in types or not lo <= v <= hi or (type(v) is float and not math.isfinite(v)):
        kind = L("整数", "integer") if integer else L("数", "number")
        raise ConfigError(L(f"settings.toml：[{section}].{key} = {v!r}，应为 [{lo}, {hi}] 内的有限{kind}",
                            f"settings.toml: [{section}].{key} = {v!r}, expected a finite {kind} in [{lo}, {hi}]"))
    return v


def _read_toml(path: Path, what: str) -> dict:
    try:
        return tomllib.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise ConfigError(L(f"{what} 不存在：{path}", f"{what} does not exist: {path}")) from None
    except tomllib.TOMLDecodeError as e:
        raise ConfigError(L(f"{what} 不是合法 TOML：{path}：{e}", f"{what} is not valid TOML: {path}: {e}")) from None


def _rel_ok(p) -> bool:
    return (isinstance(p, str) and p != "" and not p.startswith(("/", "."))
            and "\\" not in p and ".." not in p and not CONTROL_RE.search(p))


def _check_patterns(where: str, pats) -> list[str]:
    if not isinstance(pats, list) or not all(isinstance(p, str) for p in pats):
        raise ConfigError(L(f"{where}：必须是字符串列表", f"{where}: must be a list of strings"))
    for p in pats:
        try:
            re.compile(p)
        except re.error as e:
            raise ConfigError(L(f"{where}：正则 {p!r} 无法编译：{e}", f"{where}: regex {p!r} does not compile: {e}")) from None
    return pats


def _parse_dirs(where: str, raw) -> dict:
    if not isinstance(raw, dict):
        raise ConfigError(L(f"{where}.dirs：必须是表", f"{where}.dirs: must be a table"))
    for k, v in raw.items():
        if k == "extra":
            if not isinstance(v, dict):
                raise ConfigError(L(f"{where}.dirs.extra：必须是表", f"{where}.dirs.extra: must be a table"))
            for ek, ev in v.items():
                if not _rel_ok(ek) or ev not in CATEGORIES:
                    raise ConfigError(L(f"{where}.dirs.extra：{ek!r} = {ev!r} 非法（值须为 {CATEGORIES}）",
                                        f"{where}.dirs.extra: {ek!r} = {ev!r} is invalid (value must be one of {CATEGORIES})"))
        elif k not in CATEGORIES:
            raise ConfigError(L(f"{where}.dirs：未知键 {k!r}（允许 {CATEGORIES} 与 extra）",
                              f"{where}.dirs: unknown key {k!r} (allowed: {CATEGORIES} and extra)"))
        elif not _rel_ok(v):
            raise ConfigError(L(f"{where}.dirs.{k}：{v!r} 必须是不含 .. 的相对路径，且不以 / 或 . 开头",
                              f"{where}.dirs.{k}: {v!r} must be a relative path without .. and not starting with / or ."))
    return raw


def _parse_source(where: str, raw: dict) -> Source:
    title, d = raw.get("title"), raw.get("dir")
    if not isinstance(title, str) or not title.strip() or CONTROL_RE.search(title):
        raise ConfigError(L(f"{where}.title：必须是非空单行字符串", f"{where}.title: must be a non-empty single-line string"))
    if not _full(KEY_RE, d):
        raise ConfigError(L(f"{where}.dir：{d!r} 不符合 ^[a-z0-9_-]+$", f"{where}.dir: {d!r} does not match ^[a-z0-9_-]+$"))
    cat = raw.get("default_category")
    if cat is not None and cat not in ("Vorlesung", "Uebung"):
        raise ConfigError(L(f"{where}.default_category：{cat!r} 只能是 Vorlesung 或 Uebung",
                            f"{where}.default_category: {cat!r} must be Vorlesung or Uebung"))
    unknown = set(raw) - {"title", "dir", "default_category", "uebung_patterns",
                          "vorlesung_patterns", "ignore_patterns"}
    if unknown:
        raise ConfigError(L(f"{where}：未知字段 {sorted(unknown)}", f"{where}: unknown fields {sorted(unknown)}"))
    return Source(title, d, cat,
                  _check_patterns(f"{where}.uebung_patterns", raw.get("uebung_patterns", [])),
                  _check_patterns(f"{where}.vorlesung_patterns", raw.get("vorlesung_patterns", [])),
                  _check_patterns(f"{where}.ignore_patterns", raw.get("ignore_patterns", [])))


def _parse_course(i: int, raw: dict) -> Course:
    key = raw.get("key")
    where = L(f"course[{i}]（key={key!r}）", f"course[{i}] (key={key!r})")
    if not _full(KEY_RE, key):
        raise ConfigError(L(f"{where}.key：必须符合 ^[a-z0-9_-]+$", f"{where}.key: must match ^[a-z0-9_-]+$"))
    for req in ("aliases", "local_folder", "enabled", "mode", "source"):
        if req not in raw:
            raise ConfigError(L(f"{where}：缺少必填字段 {req}", f"{where}: missing required field {req}"))
    lf = raw["local_folder"]
    if (not isinstance(lf, str) or not lf or "/" in lf or "\\" in lf or ".." in lf
            or lf.startswith(".")):
        raise ConfigError(L(f"{where}.local_folder：{lf!r} 不能含 / \\ ..，不能以 . 开头",
                            f"{where}.local_folder: {lf!r} must not contain / \\ .. and must not start with ."))
    if raw["mode"] not in ("dry-run", "apply"):
        raise ConfigError(L(f"{where}.mode：{raw['mode']!r} 只能是 dry-run 或 apply",
                            f"{where}.mode: {raw['mode']!r} must be dry-run or apply"))
    if not isinstance(raw["enabled"], bool):
        raise ConfigError(L(f"{where}.enabled：必须是 true/false", f"{where}.enabled: must be true or false"))
    aliases = raw["aliases"]
    if not isinstance(aliases, list) or not all(isinstance(a, str) for a in aliases):
        raise ConfigError(L(f"{where}.aliases：必须是字符串列表", f"{where}.aliases: must be a list of strings"))
    cmd = raw.get("complete_md")
    if cmd is not None and (not isinstance(cmd, str) or not cmd.endswith(".md") or cmd.startswith(".")
                            or "/" in cmd or "\\" in cmd or CONTROL_RE.search(cmd)):
        raise ConfigError(L(f"{where}.complete_md：{cmd!r} 必须是课程根目录下的 .md 文件名",
                            f"{where}.complete_md: {cmd!r} must be an .md file name in the course root folder"))
    srcs = raw["source"]
    if not isinstance(srcs, list) or not srcs:
        raise ConfigError(L(f"{where}：至少需要一个 [[course.source]]", f"{where}: at least one [[course.source]] is required"))
    for j, sraw in enumerate(srcs):
        if not isinstance(sraw, dict):
            raise ConfigError(L(f"{where}.source[{j}]：必须写成 [[course.source]] 表",
                                f"{where}.source[{j}]: must be written as a [[course.source]] table"))
    unknown = set(raw) - {"key", "aliases", "local_folder", "complete_md", "enabled", "mode",
                          "added", "source", "dirs", "note_language"}
    if unknown:
        raise ConfigError(L(f"{where}：未知字段 {sorted(unknown)}", f"{where}: unknown fields {sorted(unknown)}"))
    nl = raw.get("note_language")
    if nl is not None and (not isinstance(nl, str) or not nl.strip() or nl.strip() == "course"
                           or CONTROL_RE.search(nl)):
        raise ConfigError(L(f"{where}.note_language：{nl!r} 必须是语言名，如 \"Deutsch\"、\"English\"",
                            f"{where}.note_language: {nl!r} must be a language name such as \"Deutsch\" or \"English\""))
    sources = [_parse_source(f"{where}.source[{j}]", s) for j, s in enumerate(srcs)]
    return Course(key, aliases, lf, raw["enabled"], raw["mode"], sources, cmd,
                  _parse_dirs(where, raw.get("dirs", {})), nl.strip() if nl else None)


def parse_course_table(data: dict, semester: str, filename: str) -> list[Course]:
    if data.get("schema") != 1:
        raise ConfigError(L(f"{filename}：schema 必须为 1", f"{filename}: schema must be 1"))
    if data.get("semester") != semester:
        raise ConfigError(L(f"{filename}：semester = {data.get('semester')!r}，与目标学期 {semester} 不一致",
                            f"{filename}: semester = {data.get('semester')!r} does not match the target semester {semester}"))
    raw_courses = data.get("course", [])
    if not isinstance(raw_courses, list):
        raise ConfigError(L(f"{filename}：course 必须写成 [[course]] 表数组", f"{filename}: course must be written as an array of [[course]] tables"))
    for i, c in enumerate(raw_courses):
        if not isinstance(c, dict):
            raise ConfigError(L(f"{filename}：course[{i}] 必须写成 [[course]] 表", f"{filename}: course[{i}] must be written as a [[course]] table"))
    courses = [_parse_course(i, c) for i, c in enumerate(raw_courses)]
    keys, titles, pairs = set(), {}, set()
    for c in courses:
        if c.key in keys:
            raise ConfigError(L(f"{filename}：key {c.key!r} 重复", f"{filename}: duplicate key {c.key!r}"))
        keys.add(c.key)
        for s in c.sources:
            if (c.key, s.dir) in pairs:
                raise ConfigError(L(f"{filename}：课程 {c.key} 的来源 dir {s.dir!r} 重复",
                                    f"{filename}: course {c.key} has duplicate source dir {s.dir!r}"))
            pairs.add((c.key, s.dir))
            if s.title in titles:
                raise ConfigError(L(f"{filename}：ILIAS 标题 {s.title!r} 同时被 {titles[s.title]} 与 {c.key} 引用",
                                    f"{filename}: ILIAS title {s.title!r} is used by both {titles[s.title]} and {c.key}"))
            titles[s.title] = c.key
    return courses


def load(vault: Path, semester: str | None = None, localcfg: Path | None = None,
         require_local: bool = True) -> Config:
    localcfg = paths.LOCALCFG if localcfg is None else localcfg
    root = paths.config_root(vault)
    settings = _read_toml(root / "settings.toml", "settings.toml")
    active = settings.get("active_semester")
    if not _full(SEMESTER_RE, active):
        raise ConfigError(L(f"settings.toml：active_semester = {active!r} 不符合 ^(WS|SS)\\d{{4}}$",
                            f"settings.toml: active_semester = {active!r} does not match ^(WS|SS)\\d{{4}}$"))
    target = active if semester is None else semester
    if not _full(SEMESTER_RE, target):
        raise ConfigError(L(f"--semester {target!r} 不符合 ^(WS|SS)\\d{{4}}$", f"--semester {target!r} does not match ^(WS|SS)\\d{{4}}$"))
    _check_patterns("settings.import.ignore_patterns", setting(settings, "import", "ignore_patterns", list))
    link_style(settings)  # validate early
    default_mirror = setting(settings, "paths", "mirror_dir", str)
    table = root / "courses" / f"{target}.toml"
    courses = parse_course_table(_read_toml(table, L("课程表", "Course table")), target, table.name)
    local = {}
    if localcfg.exists():
        local = _read_toml(localcfg, L("本机配置", "Local config"))
    elif require_local:
        raise ConfigError(L(f"缺少本机配置 {localcfg}。请创建它（不在 vault 内、不进 git），内容示例：\n{LOCALCFG_EXAMPLE}",
                            f"Local config {localcfg} is missing. Create it (outside the vault, not in git), for example:\n"
                            f"{LOCALCFG_EXAMPLE}"))
    user = local.get("username")
    if user is not None and (not isinstance(user, str) or not re.fullmatch(r"[A-Za-z0-9_.-]+", user)):
        raise ConfigError(L(f"{localcfg}：username 必须是不含空白的 KIT 用户名", f"{localcfg}: username must be a KIT user name without whitespace"))
    if require_local and user is None:
        raise ConfigError(L(f"{localcfg}：缺少 username。示例：\n{LOCALCFG_EXAMPLE}", f"{localcfg}: username is missing. Example:\n{LOCALCFG_EXAMPLE}"))
    for k in ("mirror_dir", "pferd_bin"):
        if k in local and not isinstance(local[k], str):
            raise ConfigError(L(f"{localcfg}：{k} 必须是路径字符串", f"{localcfg}: {k} must be a path string"))
    mirror = Path(local.get("mirror_dir", default_mirror)).expanduser()
    pferd_bin = Path(local.get("pferd_bin", str(paths.VENV_BIN / ("pferd.exe" if os.name == "nt" else "pferd")))).expanduser()
    return Config(vault, root, settings, target, courses, user, mirror, pferd_bin)


def select(cfg: Config, keys: list[str]) -> list[Course]:
    by_key = {c.key: c for c in cfg.courses}
    if not keys:
        chosen = [c for c in cfg.courses if c.enabled]
        if not chosen:
            raise ConfigError(L("课程表没有启用的课程，先加课", "No course is enabled in the course table; add a course first"))
        return chosen
    out = []
    for k in dict.fromkeys(keys):
        if k not in by_key:
            raise ConfigError(L(f"未知课程 {k!r}；可用：{', '.join(sorted(by_key)) or '（无）'}",
                                f"Unknown course {k!r}; available: {', '.join(sorted(by_key)) or '(none)'}"))
        if not by_key[k].enabled:
            raise ConfigError(L(f"{k} 已停用；如需同步先把 enabled 改为 true", f"{k} is disabled; set enabled to true first if you want to sync it"))
        out.append(by_key[k])
    return out
