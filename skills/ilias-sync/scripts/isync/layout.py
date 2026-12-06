"""Resolve the local course folder layout: reuse real directories case-insensitively and never create twin directories."""
import re
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path

from .i18n import L
from .config import ConfigError, Course, _rel_ok, setting

CATEGORIES = ("Vorlesung", "Uebung", "Altklausur")


def fold(name: str) -> str:
    return unicodedata.normalize("NFC", name).casefold()


@dataclass
class Layout:
    root: Path
    dirs: dict[str, str] = field(default_factory=dict)
    to_create: list[str] = field(default_factory=list)
    ambiguous: list[str] = field(default_factory=list)
    extra: dict[str, str] = field(default_factory=dict)
    missing_extra: list[str] = field(default_factory=list)
    neu: str = "_neu"

    def category_of(self, rel: str) -> str:
        parts = Path(rel).parts
        best, cat = 0, None
        for prefix, c in [*((d, k) for k, d in self.dirs.items()), *self.extra.items()]:
            pp = Path(prefix).parts
            if len(pp) > best and len(parts) > len(pp) and tuple(map(fold, parts[:len(pp)])) == tuple(map(fold, pp)):
                best, cat = len(pp), c
        if cat:
            return cat
        if len(parts) > 1 and fold(parts[0]) == fold(self.neu):
            return "_neu"
        return "其他"


def ci_lookup(root: Path, rel: str) -> tuple[str, bool, list[str]]:
    """Return (resolved relative path, whether it must be created, ambiguity notes); match segment by segment, and several directories differing only in case in one segment is ambiguous."""
    real = Path()
    segs = Path(rel).parts
    for i, seg in enumerate(segs):
        d = root / real
        hits = sorted(e.name for e in d.iterdir() if e.is_dir() and not e.is_symlink()
                      and fold(e.name) == fold(seg)) if d.is_dir() else []
        if len(hits) > 1:
            return (real.joinpath(*segs[i:]).as_posix(), False,
                    [L(f"{'、'.join((real / h).as_posix() for h in hits)} 仅大小写不同", f"{', '.join((real / h).as_posix() for h in hits)} differ only in case")])
        if not hits:
            return real.joinpath(*segs[i:]).as_posix(), True, []
        real = real / hits[0]
    return real.as_posix(), False, []


def check_settings(settings: dict) -> tuple[dict, re.Pattern]:
    """Validate [layout]: the three default directories are relative paths inside the course folder, and the derived-dir regex compiles."""
    spec = {c: setting(settings, "layout", c, str) for c in CATEGORIES}
    for c, v in spec.items():
        if not _rel_ok(v):
            raise ConfigError(L(f"settings.toml：[layout].{c} = {v!r} 必须是课程目录内的相对路径", f"settings.toml: [layout].{c} = {v!r} must be a relative path inside the course folder"))
    return spec, derived_re(settings)


def resolve(root: Path, settings: dict, course: Course) -> Layout:
    spec, _ = check_settings(settings)
    spec.update({k: v for k, v in course.dirs.items() if k != "extra"})
    lay = Layout(root)
    for cat in CATEGORIES:
        real, create, amb = ci_lookup(root, spec[cat])
        lay.dirs[cat] = real
        if create:
            lay.to_create.append(cat)
        lay.ambiguous += amb
    for rel, cat in (course.dirs.get("extra") or {}).items():
        real, create, amb = ci_lookup(root, rel)
        lay.ambiguous += amb
        if create:
            lay.missing_extra.append(rel)
        elif not amb:
            lay.extra[real] = cat
    real, _, amb = ci_lookup(root, "_neu")
    lay.neu, lay.ambiguous = real, list(dict.fromkeys(lay.ambiguous + amb))
    return lay


def derived_re(settings: dict) -> re.Pattern:
    raw = setting(settings, "layout", "derived_dir_regex", str)
    try:
        return re.compile(raw)
    except re.error as e:
        raise ConfigError(L(f"settings.toml：[layout].derived_dir_regex 无法编译：{e}", f"settings.toml: [layout].derived_dir_regex does not compile: {e}")) from None
