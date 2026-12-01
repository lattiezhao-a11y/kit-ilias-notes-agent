"""Walk the mirror and the local course folder and compute sha256."""
import hashlib
import os
import re
import stat
from dataclasses import dataclass
from pathlib import Path

from .i18n import L
from .config import Course
from .layout import Layout


@dataclass(frozen=True)
class MFile:
    mirror_path: str
    source_dir: str
    ilias_path: str
    name: str
    ext: str
    size: int
    sha256: str


@dataclass(frozen=True)
class LFile:
    rel_path: str
    name: str
    ext: str
    size: int
    sha256: str
    category: str


def sha256_of(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _raise(e: OSError):
    raise e


def _walk(root: Path, skip_dir) -> list[Path]:
    out = []
    for cur, dnames, fnames in os.walk(root, onerror=_raise):
        dnames[:] = sorted(d for d in dnames if not skip_dir(d) and not os.path.islink(Path(cur, d)))
        out += [Path(cur, f) for f in fnames]
    return sorted(out, key=lambda p: p.as_posix())


def _regular_size(p: Path) -> int | None:
    st = p.lstat()
    return st.st_size if stat.S_ISREG(st.st_mode) else None


def _ext(name: str) -> str:
    return os.path.splitext(name)[1].lower()


def scan_mirror(pferd_dir: Path, semester: str, course: Course, known: set[str]) -> tuple[list[MFile], list[str]]:
    """Yield only files the remote confirmed to exist this run (in the known snapshot); the rest go to gone."""
    files, gone = [], []
    for src in course.sources:
        base = pferd_dir / semester / course.key / src.dir
        if not base.is_dir():
            continue
        for p in _walk(base, lambda d: d.startswith(".")):
            size = _regular_size(p)
            if not size or p.name.startswith(".") or p.name.endswith(".ilias-tmp"):
                continue
            mp = p.relative_to(pferd_dir).as_posix()
            if mp not in known:
                gone.append(mp)
                continue
            files.append(MFile(mp, src.dir, p.relative_to(base).as_posix(), p.name, _ext(p.name), size, sha256_of(p)))
    return sorted(files, key=lambda f: f.mirror_path), sorted(gone)


def scan_local(layout: Layout, derived: re.Pattern) -> list[LFile]:
    root = layout.root
    if not root.is_dir():
        return []
    out = []
    for p in _walk(root, lambda d: derived.fullmatch(d) is not None):
        size = _regular_size(p)
        if size is None or p.name.endswith(".ilias-tmp"):
            continue
        rel = p.relative_to(root).as_posix()
        out.append(LFile(rel, p.name, _ext(p.name), size, sha256_of(p), layout.category_of(rel)))
    return sorted(out, key=lambda f: f.rel_path)


def scan_archive(archive_course_dir: Path) -> set[str]:
    if not archive_course_dir.is_dir():
        return set()
    return {sha256_of(p) for p in _walk(archive_course_dir, lambda d: False)
            if _regular_size(p) is not None and not p.name.endswith(".ilias-tmp")}
