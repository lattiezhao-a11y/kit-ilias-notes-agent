"""Apply a plan: temp file, verify, atomic replace; back up before overwriting; delete stale _txt; record the source. Writes are limited to an allow-list."""
import datetime
import os
import re
import shutil
from pathlib import Path, PurePosixPath

from .i18n import L
from . import state as st
from .layout import Layout
from .plan import CoursePlan, Entry
from .scan import sha256_of

TMP_RE = re.compile(r"^\..+\.ilias-tmp$")
CATS = ("Vorlesung", "Uebung", "Altklausur")


class Refused(Exception):
    """The write target is outside the allow-list or is a symlink."""


def allowed_dirs(vault: Path, cp: CoursePlan, archive_dir: str) -> list[Path]:
    lay, root = cp.layout, vault / "Courses" / cp.course.local_folder
    dirs = [root / lay.dirs["Vorlesung"], root / lay.dirs["Uebung"], root / lay.neu,
            vault / archive_dir / cp.course.local_folder]
    return [d.resolve() for d in dirs]


def assert_inside(path: Path, allowed: list[Path]) -> None:
    if path.is_symlink():
        raise Refused(L(f"拒绝写入符号链接：{path}", f"Refusing to write to a symlink: {path}"))
    parent = path.parent.resolve()
    if not any(parent.is_relative_to(a) for a in allowed):
        raise Refused(L(f"拒绝写入白名单之外的位置：{path}", f"Refusing to write outside the allow-list: {path}"))


def copy_verified(src: Path, dst: Path) -> str:
    """Copy to .<name>.ilias-tmp in the same directory, fsync, check sha256, then replace atomically; mtime = now. Returns the sha256."""
    tmp = dst.with_name(f".{dst.name}.ilias-tmp")
    try:
        shutil.copyfile(src, tmp)
        with open(tmp, "rb") as fh:
            os.fsync(fh.fileno())
        want, got = sha256_of(src), sha256_of(tmp)
        if want != got:
            raise OSError(L(f"复制后校验失败：{src} → {dst}", f"Verification after copy failed: {src} -> {dst}"))
        os.replace(tmp, dst)
        return got
    except BaseException:
        tmp.unlink(missing_ok=True)
        raise


def cleanup_tmp(dirs: list[Path]) -> list[str]:
    removed = []
    for d in dirs:
        if d.is_dir():
            for p in sorted(d.rglob("*")):
                if TMP_RE.fullmatch(p.name) and p.is_file() and not p.is_symlink():
                    p.unlink()
                    removed.append(str(p))
    return removed


def backup_path(archive_course: Path, category: str, local: Path, old_sha: str, now: datetime.datetime) -> Path:
    cat = category if category in CATS else L("其他", "Other")
    base = archive_course / cat / f"{local.stem}__{now:%Y-%m-%d}{local.suffix}"
    if not base.exists() or sha256_of(base) == old_sha:
        return base
    return base.with_name(f"{local.stem}__{now:%Y-%m-%d_%H%M%S}{local.suffix}")


def txt_names(pdfs: list[str]) -> dict[str, str]:
    """Same rule as txt_names in course-consolidate/extract_pdf.py (a shared test keeps them in sync)."""
    groups = {}
    for rel in sorted(pdfs):
        groups.setdefault(PurePosixPath(rel).stem, []).append(rel)
    names = {rels[0]: f"{stem}.txt" for stem, rels in groups.items()}
    used = set(names.values())
    for stem, rels in groups.items():
        for rel in rels[1:]:
            base = f"{PurePosixPath(rel).parent.name or '_'}__{stem}"
            name, n = f"{base}.txt", 2
            while name in used:
                name, n = f"{base}-{n}.txt", n + 1
            names[rel] = name
            used.add(name)
    return names


def stale_txt(root: Path, lay: Layout, rel: str, category: str, derived) -> tuple[list[Path], list[Path]]:
    """Return (txt files to delete, txt files to keep). Candidates: <stem>.txt in the same-directory _txt, and the one in the category-root _txt derived by the conflict rule;
    an unprefixed name in the category root may belong to another PDF when 2 or more PDFs share the stem, so it is kept."""
    pdf = root / rel
    cands = [pdf.parent / "_txt" / f"{pdf.stem}.txt"]
    cat_root = next((root / d for d, c in lay.extra.items() if rel.startswith(d.rstrip("/") + "/")), None)
    if cat_root is None and category in CATS:
        cat_root = root / lay.dirs[category]
    same_stem = 0
    if cat_root is not None and cat_root.is_dir() and pdf.is_relative_to(cat_root):
        pdfs = []
        for cur, dnames, fnames in os.walk(cat_root):
            dnames[:] = [d for d in dnames if not derived.fullmatch(d)]
            pdfs += [Path(cur, f).relative_to(cat_root).as_posix() for f in fnames if f.lower().endswith(".pdf")]
        same_stem = sum(PurePosixPath(p).stem == pdf.stem for p in pdfs)
        c2 = cat_root / "_txt" / txt_names(pdfs)[pdf.relative_to(cat_root).as_posix()]
        if c2 not in cands:
            cands.append(c2)
    remove, kept = [], []
    for c in cands:
        if not c.is_file():
            continue
        shared = cat_root is not None and c.parent == cat_root / "_txt" and c.name == f"{pdf.stem}.txt"
        (kept if shared and same_stem >= 2 else remove).append(c)
    return remove, kept
