#!/usr/bin/env python3
"""Extract PDFs to plain text in bulk for quickly skimming past exams, exercises and lecture notes; folder mode only extracts missing or outdated files.

Much faster and cheaper than reading page images one by one: pull the text out first and skim it, then look at the
original image of the key pages (only figures and handwritten symbols need the image).

Usage (needs pypdf; run with the isolated-environment interpreter):
    ~/.local/share/ilias-sync/venv/bin/python extract_pdf.py <file or folder> [output dir] [--force] [--dry-run]

- A single PDF: its text is printed to stdout.
- A folder: finds all PDFs recursively (skipping derived/hidden directories such as _txt and *_img) and extracts
  each to a .txt in the output dir (default <folder>/_txt). txt missing -> extract (NEW); txt older than the PDF ->
  re-extract (STALE); otherwise skip (SKIP). --force re-extracts everything, --dry-run only lists the actions.
  PDFs with the same name in different subdirectories: the first uses <stem>.txt, the others <parent dir name>__<stem>.txt.
Each page is preceded by a [p.N] marker so text can be traced back to the page in the original PDF.
"""
import argparse
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from i18n import L  # noqa: E402
from manifest_lib import DERIVED_RE  # noqa: E402

VENV_PY = "~/.local/share/ilias-sync/venv/bin/python"


class NoPypdf(Exception):
    """The current interpreter has no pypdf."""


def extract(path: Path) -> str:
    try:
        from pypdf import PdfReader
    except ImportError:
        raise NoPypdf(L(f"当前解释器没有 pypdf，请用 {VENV_PY} 运行本脚本", f"The current interpreter has no pypdf; run this script with {VENV_PY}")) from None
    out = []
    for i, page in enumerate(PdfReader(path).pages, 1):
        out.append(f"\n===== [p.{i}] {path.name} =====\n{page.extract_text() or ''}")
    return "\n".join(out)


def _raise(e: OSError):
    raise e


def find_pdfs(folder: Path) -> list[str]:
    found = []
    for cur, dnames, fnames in os.walk(folder, onerror=_raise):
        dnames[:] = sorted(d for d in dnames if not DERIVED_RE.fullmatch(d))
        rel = Path(cur).relative_to(folder)
        found += [(rel / f).as_posix() for f in fnames if f.lower().endswith(".pdf") and not f.startswith(".")]
    return sorted(found)


def txt_names(pdfs: list[str]) -> tuple[dict[str, str], list[list[str]]]:
    """txt file name of each PDF plus the clash groups; for equal stems the first uses <stem>.txt, the rest <parent dir name>__<stem>.txt (on another clash -2, -3, ...)."""
    groups = {}
    for rel in sorted(pdfs):
        groups.setdefault(Path(rel).stem, []).append(rel)
    names = {rels[0]: f"{stem}.txt" for stem, rels in groups.items()}
    used = set(names.values())
    for stem, rels in groups.items():
        for rel in rels[1:]:
            base = f"{Path(rel).parent.name or '_'}__{stem}"
            name, n = f"{base}.txt", 2
            while name in used:
                name, n = f"{base}-{n}.txt", n + 1
            names[rel] = name
            used.add(name)
    return names, [r for r in groups.values() if len(r) > 1]


def txt_path_for(pdf: Path, folder: Path, outdir: Path | None = None) -> Path:
    names, _ = txt_names(find_pdfs(folder))
    return (outdir or folder / "_txt") / names[pdf.relative_to(folder).as_posix()]


def write_atomic(dst: Path, text: str) -> None:
    dst.parent.mkdir(parents=True, exist_ok=True)
    tmp = dst.with_name(f"{dst.name}.{os.getpid()}.tmp")  # one temp file per process, so parallel writes of the same target do not collide
    try:
        tmp.write_text(text, encoding="utf-8")
        os.replace(tmp, dst)
    except BaseException:
        tmp.unlink(missing_ok=True)
        raise


def _process(rel: str, src: Path, dst: Path, force: bool, dry: bool) -> str:
    try:
        tag = ("FORCE" if force else "NEW" if not dst.exists()
               else "STALE" if dst.stat().st_mtime < src.stat().st_mtime else "SKIP")
        if tag == "SKIP":
            print(L(f"SKIP {rel}（已是最新）", f"SKIP {rel} (up to date)"))
        elif dry:
            print(L(f"{tag} {rel} -> {dst}（预览，未写入）", f"{tag} {rel} -> {dst} (preview, not written)"))
        else:
            write_atomic(dst, extract(src))
            print(f"{tag} {rel} -> {dst}")
        return tag
    except NoPypdf:
        raise
    except Exception as e:
        print(f"FAIL {rel}: {e}", file=sys.stderr)
        return "FAIL"


def run_folder(folder: Path, outdir: Path, force: bool, dry: bool) -> int:
    pdfs = find_pdfs(folder)
    names, clashes = txt_names(pdfs)
    for group in clashes:
        print(L(f"WARN 同名 PDF：{', '.join(group)} → {', '.join(names[r] for r in group)}",
                f"WARN PDFs with the same name: {', '.join(group)} -> {', '.join(names[r] for r in group)}"))
    count = {"NEW": 0, "STALE": 0, "FORCE": 0, "SKIP": 0, "FAIL": 0}
    for rel in pdfs:
        src, dst = folder / rel, outdir / names[rel]
        tag = _process(rel, src, dst, force, dry)
        count[tag] += 1
    orphans = sorted(p.name for p in outdir.glob("*.txt") if p.name not in names.values()) if outdir.is_dir() else []
    for o in orphans:
        print(L(f"ORPHAN {o}（没有对应的 PDF，未删除）", f"ORPHAN {o} (no matching PDF, not deleted)"))
    done = count["NEW"] + count["STALE"] + count["FORCE"]
    print(f"{'would extract' if dry else 'extracted'} {done} (new {count['NEW']}, stale {count['STALE']}, "
          f"force {count['FORCE']}), skipped {count['SKIP']}, failed {count['FAIL']}")
    return 1 if count["FAIL"] else 0


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=L("把 PDF 抽成带页码标记的纯文本", "Extract PDFs to plain text with page markers"))
    p.add_argument("target", help=L("单个 PDF 或文件夹", "a single PDF or a folder"))
    p.add_argument("outdir", nargs="?", help=L("输出目录，默认 <文件夹>/_txt", "output directory, default <folder>/_txt"))
    p.add_argument("--force", action="store_true", help=L("全部重新抽取", "re-extract everything"))
    p.add_argument("--dry-run", action="store_true", help=L("只列出将要执行的动作", "only list the actions that would be taken"))
    args = p.parse_args(argv)
    target = Path(args.target)
    try:
        if target.is_file():
            sys.stdout.reconfigure(encoding="utf-8")
            print(extract(target))
            return 0
        if not target.is_dir():
            print(L(f"不存在：{target}", f"does not exist: {target}"), file=sys.stderr)
            return 2
        return run_folder(target, Path(args.outdir) if args.outdir else target / "_txt", args.force, args.dry_run)
    except NoPypdf as e:
        print(e, file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
