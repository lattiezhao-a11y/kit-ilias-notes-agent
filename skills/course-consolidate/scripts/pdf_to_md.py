#!/usr/bin/env python3
"""Convert PDFs to Markdown with a local MinerU (formulas as LaTeX, tables preserved); folder mode only converts missing or outdated files.

Much more accurate than plain text from pdftotext/pypdf (formulas are no longer garbled) and cheaper to read in tokens.
Figures, scans and handwritten symbols still have to be checked against the PDF pages.

Usage (standard library only, the system python3 is enough):
    python3 pdf_to_md.py <file or folder...> [--force] [--dry-run] [--timeout seconds]

- A single PDF: its Markdown is printed to stdout.
- A folder (usually a whole course directory): finds all PDFs recursively (lectures, exercises, solutions, past
  exams, tutorials, ...), skipping derived/hidden directories such as _txt, _md and *_img, the unsorted _neu/, and
  "(Handout)" versions whose full version exists; each is converted to `_md/<stem>.md` in **its own folder**.
  md missing -> convert (NEW); md older than the PDF -> re-convert (STALE); otherwise skip (SKIP).
Every page is preceded by MinerU's `<!-- page N of M -->` marker so text can be traced back to the page in the PDF.
In MinerU's md, figures are only placeholder links (`![Image block](doc:.../page:N/block:K)`); this script exports
each image block to `_md/<stem>_img/pNNN_bK.png` and rewrites the link, so the md carries its own images and no
separate screenshots are needed.
`--images-only`: do not re-parse, only export the images for existing md files (for md produced by older versions).

MinerU location: environment variable MINERU_BIN, default ~/.local/share/mineru/venv/bin/mineru
(Windows: ~/.local/share/mineru/venv/Scripts/mineru.exe).
Without MinerU, a plain-text fallback (pdftotext or pypdf) writes the same `_md/<stem>.md` with page markers but
without LaTeX formulas, tables or images; such files start with `<!-- converter: text-fallback -->` and are
re-converted automatically (as STALE) once MinerU is installed.
If the local server is not running it is started automatically (from the home directory, so the current directory cannot shadow modules).
"""
import argparse
import contextlib
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import extract_pdf as ep  # noqa: E402
import portable  # noqa: E402
from i18n import L  # noqa: E402

DEFAULT_BIN = ("~/.local/share/mineru/venv/Scripts/mineru.exe" if os.name == "nt"
               else "~/.local/share/mineru/venv/bin/mineru")
FALLBACK_MARK = "<!-- converter: text-fallback -->"
USE_FALLBACK = False   # set in main() when MinerU is not installed
POLL_SECONDS = 5
WAITING = ("still in progress", "not ready", "not running")


class MinerUError(Exception):
    """MinerU is unavailable or the conversion failed."""


def mineru_bin() -> str:
    vault = Path(__file__).resolve().parents[4]
    if (vault / ".claude/skills/course-consolidate/.text-only").is_file():
        raise MinerUError(L("此笔记库已选择轻量模式", "Lightweight mode selected for this vault"))
    path = Path(os.environ.get("MINERU_BIN") or DEFAULT_BIN).expanduser()
    if not path.exists():
        raise MinerUError(L(f"找不到 MinerU：{path}（可用环境变量 MINERU_BIN 指定）", f"MinerU not found: {path} (set the environment variable MINERU_BIN)"))
    return str(path)


def mineru_available() -> bool:
    try:
        mineru_bin()
        return True
    except MinerUError:
        return False


def convert_text(path: Path) -> str:
    """Plain-text fallback without MinerU: page markers like MinerU's, no formulas, tables or images."""
    pages = portable.pdf_pages(path)
    if pages is None:
        raise MinerUError(L("没有 MinerU，纯文本提取也失败（缺 pdftotext/pypdf，或是扫描件、加密、损坏）",
                            "No MinerU, and plain-text extraction failed too (no pdftotext/pypdf, or scanned, encrypted or broken)"))
    n = len(pages)
    return FALLBACK_MARK + "\n" + "".join(f"\n<!-- page {i} of {n} -->\n\n{t.strip()}\n" for i, t in enumerate(pages, 1))


def is_fallback(md: Path) -> bool:
    try:
        with open(md, encoding="utf-8", errors="ignore") as fh:
            return fh.read(len(FALLBACK_MARK)) == FALLBACK_MARK
    except OSError:
        return False


def _run(args: list[str], timeout: float) -> tuple[int, str]:
    r = subprocess.run(args, capture_output=True, text=True, encoding="utf-8", errors="replace", cwd=Path.home(), timeout=timeout)
    return r.returncode, (r.stdout or "") + (r.stderr or "")


def ensure_server(binary: str) -> None:
    code, out = _run([binary, "server", "status"], 60)
    if code == 0 and "not running" not in out:
        return
    code, out = _run([binary, "server", "start"], 120)
    if code != 0:
        raise MinerUError(L(f"MinerU 服务启动失败：{out.strip()[-500:]}", f"MinerU server failed to start: {out.strip()[-500:]}"))


def convert(path: Path, timeout: float = 1800, sleep=time.sleep, clock=time.monotonic, pages: str = "all") -> str:
    """Convert the whole file (or the page range given by `pages`). The CLI returns early when the server is not ready
    or parsing takes longer than 60 seconds, so it is called repeatedly until a result arrives.
    For a page range MinerU still emits absolute page numbers (<!-- page 3 of 17 -->), so the pieces can be concatenated directly."""
    binary = mineru_bin()
    ensure_server(binary)
    deadline = clock() + timeout
    with tempfile.TemporaryDirectory(prefix="pdf_to_md_") as tmp:
        out_file = Path(tmp) / "out.md"
        while True:
            code, out = _run([binary, "parse", str(path.resolve()), "--pages", pages, "--tier", "basic",
                              "-o", str(out_file)], 600)
            if code == 0 and out_file.exists():
                return out_file.read_text(encoding="utf-8")
            if "not running" in out.lower():
                ensure_server(binary)  # the server stopped midway (e.g. shut down by another process): restart it and continue
            elif not any(w in out.lower() for w in WAITING):
                raise MinerUError(L(f"MinerU 转换失败（exit {code}）：{out.strip()[-500:]}", f"MinerU conversion failed (exit {code}): {out.strip()[-500:]}"))
            if clock() >= deadline:
                raise MinerUError(L(f"MinerU 转换超时（{timeout:.0f} 秒）", f"MinerU conversion timed out ({timeout:.0f} s)"))
            sleep(POLL_SECONDS)


DOC_IMG_RE = re.compile(r"!\[([^\]]*)\]\((doc:[^)\s]+/page:(\d+)/block:(\d+))\)")


def _read_image(locator: str, out: Path) -> bool:
    code, _ = _run([mineru_bin(), "read", locator, "-f", "image", "-o", str(out)], 120)
    return code == 0 and out.exists()


def export_images(text: str, md_path: Path, read=None, overwrite: bool = False) -> tuple[str, int, int]:
    """Export doc: placeholder images to <stem>_img/pNNN_bK.png and rewrite the links; placeholders that cannot be exported are kept. Returns (new text, successes, failures).

    overwrite=True is for a PDF that was just re-parsed: existing images of the same name belong to the old PDF and
    must be overwritten (otherwise the new md would reference old images).
    With --images-only nothing is overwritten (the images and the md come from the same parse)."""
    read = read or _read_image
    img_dir = md_path.parent / f"{md_path.stem}_img"
    ok = bad = 0

    def sub(m):
        nonlocal ok, bad
        name = f"p{int(m.group(3)):03d}_b{m.group(4)}.png"
        out = img_dir / name
        if overwrite or not out.exists():
            img_dir.mkdir(parents=True, exist_ok=True)
            if not read(m.group(2), out):
                bad += 1
                return m.group(0)
        ok += 1
        return f"![{m.group(1)}](<{img_dir.name}/{name}>)"
    return DOC_IMG_RE.sub(sub, text), ok, bad


HANDOUT_RE = re.compile(r"\s*\(handout\)", re.IGNORECASE)


def find_pdfs(folder: Path) -> list[str]:
    """All PDFs except unsorted ones in _neu/ and "(Handout)" versions whose full version is in the same directory."""
    rels = [rel for rel in ep.find_pdfs(folder) if "_neu" not in Path(rel).parts[:-1]]
    lower = {rel.lower() for rel in rels}
    return [rel for rel in rels if not (HANDOUT_RE.search(Path(rel).name)
                                        and HANDOUT_RE.sub("", rel).lower() in lower)]


# PDFs above this page count are mostly reference manuals (e.g. the 1772-page Intel SDM): converting one takes very
# long, MinerU's memory can hit the limit and get it killed by oomd, and they are of no use for writing notes.
# Not converted by default; use --force to convert one on its own.
MAX_PAGES = int(os.environ.get("PDF_TO_MD_MAX_PAGES", "400"))


def page_count(pdf: Path) -> int | None:
    return portable.pdf_page_count(pdf)


CHUNK_PAGES = 100
# PDFs above MAX_PAGES: exam-relevant ones (exercises, exams, lecture notes/scripts) are converted in chunks; reference books and manuals are not.
EXAM_DIR_RE = re.compile(r"^(altklausur|uebung|übung|tutor|tutorium|exercise|exam)", re.I)
LECTURE_NAME_RE = re.compile(r"(skript|script|vorlesung|folien|slides|lecture|kapitel|chapter|(^|[^a-z])vl[ _-]?\d)", re.I)
REFERENCE_NAME_RE = re.compile(r"(manual|sdm|handbuch|reference|referenz|book|buch|standard|spec|datasheet|datenblatt)", re.I)
ARCHIVE_ROOT: Path | None = None   # --archive-dir: before re-converting an updated PDF, move the old md and images to <ARCHIVE_ROOT>/<course dir name>/...


def is_exam_material(rel: str) -> bool:
    parts = Path(rel).parts
    if any(EXAM_DIR_RE.match(p) for p in parts[:-1]):
        return True
    name = Path(rel).stem
    return bool(LECTURE_NAME_RE.search(name)) and not REFERENCE_NAME_RE.search(name)


def convert_chunked(src: Path, n: int, dst: Path, timeout: float, conv=None) -> str:
    """Convert in chunks of CHUNK_PAGES pages and concatenate; each chunk is first saved in _md/.<stem>.parts/, so a rerun after an interruption skips finished chunks."""
    conv = conv or convert
    parts = dst.parent / f".{dst.stem}.parts"
    parts.mkdir(parents=True, exist_ok=True)
    texts = []
    for a in range(1, n + 1, CHUNK_PAGES):
        b = min(a + CHUNK_PAGES - 1, n)
        part = parts / f"{a:05d}-{b:05d}.md"
        if not part.exists() or part.stat().st_mtime < src.stat().st_mtime:
            ep.write_atomic(part, conv(src, timeout, pages=f"{a}-{b}"))
            print(L(f"  … {src.name} 第 {a}-{b} 页已转（共 {n} 页）", f"  ... {src.name} pages {a}-{b} converted (of {n})"), flush=True)
        texts.append(part.read_text(encoding="utf-8").strip("\n"))
    return "\n\n".join(texts) + "\n"


def archive_old(dst: Path, folder: Path | None, today: str | None = None) -> None:
    """Before re-converting, move the old md and <stem>_img/ into the archive (same name gets a date, an existing one a counter). Nothing is deleted."""
    if ARCHIVE_ROOT is None or folder is None or not dst.exists():
        return
    today = today or time.strftime("%Y-%m-%d")
    base = ARCHIVE_ROOT / folder.name / dst.parent.relative_to(folder)
    base.mkdir(parents=True, exist_ok=True)
    k = 0
    while True:
        tag = today + (f"_{k}" if k else "")
        md_to, img_to = base / f"{dst.stem}__{tag}.md", base / f"{dst.stem}_img__{tag}"
        if not md_to.exists() and not img_to.exists():
            break
        k += 1
    shutil.move(str(dst), md_to)
    img = dst.parent / f"{dst.stem}_img"
    if img.is_dir():
        shutil.move(str(img), img_to)


def md_path_for(pdf: Path) -> Path:
    return pdf.parent / "_md" / f"{pdf.stem}.md"


def _process(rel: str, src: Path, dst: Path, force: bool, dry: bool, timeout: float,
             pages=None, folder: Path | None = None) -> str:
    pages = pages or page_count
    try:
        tag = ("FORCE" if force else "NEW" if not dst.exists()
               else "STALE" if dst.stat().st_mtime < src.stat().st_mtime
               or (not USE_FALLBACK and mineru_available() and is_fallback(dst)) else "SKIP")
        n = pages(src) if tag in ("NEW", "STALE", "FORCE") else None
        chunked = bool(n and n > MAX_PAGES) and not USE_FALLBACK
        if n and n > MAX_PAGES and tag != "FORCE" and not is_exam_material(rel):
            print(L(f"BIG {rel}（{n} 页，超过 {MAX_PAGES} 页且不像讲义/练习/考卷，当作参考资料不转；需要时 --force 单独转）",
                    f"BIG {rel} ({n} pages, over {MAX_PAGES} and not like lecture/exercise/exam material; treated as reference and not converted; use --force to convert it on its own)"))
            return "BIG"
        if tag == "SKIP":
            print(L(f"SKIP {rel}（已是最新）", f"SKIP {rel} (up to date)"))
        elif dry:
            print(L(f"{tag} {rel} -> {dst}（预览，未写入）", f"{tag} {rel} -> {dst} (preview, not written)"))
        else:
            with conversion_lock():  # lock per file; check again after getting the lock, another process may just have converted it
                if not force and dst.exists() and dst.stat().st_mtime >= src.stat().st_mtime:
                    print(L(f"SKIP {rel}（刚被另一个进程转好）", f"SKIP {rel} (just converted by another process)"))
                    return "SKIP"
                started = time.monotonic()
                if USE_FALLBACK:
                    raw = convert_text(src)
                else:
                    raw = convert_chunked(src, n, dst, timeout) if chunked else convert(src, timeout)
                if tag in ("STALE", "FORCE"):
                    archive_old(dst, folder)
                text, imgs, bad = (raw, 0, 0) if USE_FALLBACK else export_images(raw, dst, overwrite=True)
                ep.write_atomic(dst, text)
                if chunked:
                    shutil.rmtree(dst.parent / f".{dst.stem}.parts", ignore_errors=True)
            extra = (L(f"，图 {imgs}", f", {imgs} images")
                     + (L(f"，{bad} 张导出失败（保留占位）", f", {bad} failed to export (placeholder kept)") if bad else "")
                     if imgs or bad else "")
            print(L(f"{tag} {rel} -> {dst}（{time.monotonic() - started:.0f} 秒{extra}）",
                    f"{tag} {rel} -> {dst} ({time.monotonic() - started:.0f} s{extra})"), flush=True)
        return tag
    except Exception as e:
        print(f"FAIL {rel}: {e}", file=sys.stderr, flush=True)
        return "FAIL"


def images_only(folder: Path, dry: bool) -> int:
    """Without re-parsing: export the images for the doc: placeholders in existing md files."""
    total = failed = files = 0
    for rel in find_pdfs(folder):
        md = md_path_for(folder / rel)
        if not md.exists():
            continue
        text = md.read_text(encoding="utf-8")
        n = len(DOC_IMG_RE.findall(text))
        if not n:
            continue
        files += 1
        if dry:
            print(L(f"IMAGES {rel}: {n}（预览）", f"IMAGES {rel}: {n} (preview)"))
            total += n
            continue
        new, ok, bad = export_images(text, md)
        if new != text:
            ep.write_atomic(md, new)
        total, failed = total + ok, failed + bad
        print(f"IMAGES {rel}: {ok}" + (L(f"，失败 {bad}", f", failed {bad}") if bad else ""), flush=True)
    print(f"{'would export' if dry else 'exported'} {total} images in {files} files, failed {failed}")
    return 1 if failed else 0


def run_folder(folder: Path, force: bool, dry: bool, timeout: float) -> int:
    pdfs = find_pdfs(folder)
    targets = {rel: md_path_for(folder / rel) for rel in pdfs}
    seen: dict[Path, str] = {}
    for rel, dst in targets.items():
        if dst in seen:
            print(L(f"WARN 同名 PDF（只差大小写/扩展名）：{seen[dst]}, {rel} → 只转第一个",
              f"WARN PDFs with the same name (differ only in case/extension): {seen[dst]}, {rel} -> only the first is converted"))
        seen.setdefault(dst, rel)
    count = {"NEW": 0, "STALE": 0, "FORCE": 0, "SKIP": 0, "BIG": 0, "FAIL": 0}
    for dst, rel in seen.items():
        count[_process(rel, folder / rel, dst, force, dry, timeout, folder=folder)] += 1
    md_dirs = sorted({d.parent for d in seen} | set(folder.rglob("_md")))
    orphans = sorted(p for d in md_dirs if d.is_dir() for p in d.glob("*.md") if p not in seen)
    for o in orphans:
        print(L(f"ORPHAN {o.relative_to(folder).as_posix()}（没有对应的 PDF，未删除）", f"ORPHAN {o.relative_to(folder).as_posix()} (no matching PDF, not deleted)"))
    done = count["NEW"] + count["STALE"] + count["FORCE"]
    print(f"{'would convert' if dry else 'converted'} {done} (new {count['NEW']}, stale {count['STALE']}, "
          f"force {count['FORCE']}), skipped {count['SKIP']}, too big {count['BIG']}, failed {count['FAIL']}")
    return 1 if count["FAIL"] else 0


LOCK_PATH = "~/.local/share/mineru/pdf_to_md.lock"
RUNNING_DIR = "~/.local/share/mineru/running"


@contextlib.contextmanager
def conversion_lock():
    """Let only one process convert a file at a time; several processes (background conversion, top-up during consolidation) alternate per file."""
    path = Path(os.environ.get("PDF_TO_MD_LOCK") or LOCK_PATH).expanduser()
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "a+") as fh:
        portable.lock(fh)
        try:
            yield
        finally:
            portable.unlock(fh)


def running_dir() -> Path:
    return Path(os.environ.get("PDF_TO_MD_RUNNING") or RUNNING_DIR).expanduser()


@contextlib.contextmanager
def running_marker():
    """Hold a lock on running/<pid>.lock for the whole conversion run, so others can see that a conversion is running
    (weekly.py ready) on any operating system. Stale files of finished runs are removed."""
    d = running_dir()
    d.mkdir(parents=True, exist_ok=True)
    for f in d.glob("*.lock"):
        if not portable.is_locked(f):
            f.unlink(missing_ok=True)
    path = d / f"{os.getpid()}.lock"
    with open(path, "a+") as fh:
        portable.lock(fh)
        try:
            yield
        finally:
            portable.unlock(fh)
    path.unlink(missing_ok=True)


def conversion_running() -> bool:
    d = running_dir()
    return d.is_dir() and any(portable.is_locked(f) for f in d.glob("*.lock"))


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=L("用 MinerU 把 PDF 转成带页码标记的 Markdown", "Convert PDFs to Markdown with page markers using MinerU"))
    p.add_argument("targets", nargs="+", help=L("单个 PDF，或一个/多个文件夹（如课程目录）", "a single PDF, or one or more folders (e.g. course directories)"))
    p.add_argument("--force", action="store_true", help=L("全部重新转换", "re-convert everything"))
    p.add_argument("--dry-run", action="store_true", help=L("只列出将要执行的动作", "only list the actions that would be taken"))
    p.add_argument("--images-only", action="store_true", help=L("不重新解析，只给已有 md 补导图片", "do not re-parse, only export images for existing md files"))
    p.add_argument("--timeout", type=float, default=1800, help=L("单个 PDF 最长等待秒数，默认 1800", "maximum seconds to wait per PDF, default 1800"))
    p.add_argument("--archive-dir", help=L("PDF 更新后重转前，把旧 md 和旧图移到 <此目录>/<课程目录名>/…", "before re-converting an updated PDF, move the old md and images to <this dir>/<course dir name>/..."))
    args = p.parse_args(argv)
    global ARCHIVE_ROOT
    if args.archive_dir:
        ARCHIVE_ROOT = Path(args.archive_dir)
    targets = [Path(t) for t in args.targets]
    try:
        if len(targets) == 1 and targets[0].is_file():
            sys.stdout.reconfigure(encoding="utf-8")
            print(convert(targets[0], args.timeout) if mineru_available() else convert_text(targets[0]))
            return 0
        missing = [t for t in targets if not t.is_dir()]
        if missing:
            print(L(f"不存在或不是文件夹：{', '.join(map(str, missing))}", f"does not exist or is not a folder: {', '.join(map(str, missing))}"), file=sys.stderr)
            return 2
        if args.images_only:
            if not args.dry_run:
                mineru_bin()
            return max(images_only(t, args.dry_run) for t in targets)
        if args.dry_run:
            return max(run_folder(t, args.force, True, args.timeout) for t in targets)
        global USE_FALLBACK
        if not mineru_available():
            USE_FALLBACK = True
            print(L("WARN 没有找到 MinerU：改用纯文本提取（没有 LaTeX 公式、表格和图片）。装好 MinerU 后再运行一次，这些文件会自动重转。",
                    "WARN MinerU not found: using plain-text extraction (no LaTeX formulas, tables or images). "
                    "Run again after installing MinerU and these files are re-converted automatically."), flush=True)
        codes = []
        with running_marker():
            for t in targets:
                if len(targets) > 1:
                    print(f"===== {t} =====", flush=True)
                codes.append(run_folder(t, args.force, False, args.timeout))
        return max(codes)
    except MinerUError as e:
        print(e, file=sys.stderr)
        return 2

if __name__ == "__main__":
    sys.exit(main())
