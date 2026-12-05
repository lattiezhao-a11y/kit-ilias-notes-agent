"""Guess the language of a course from its lecture material (German or English), and store it in the course table.

The guess counts very common function words in the lecture text (the `_md` conversion if present, otherwise the
first pages via pdftotext). It is deliberately simple and only used once, when a course is added; the result is
written to the course table so every later consolidation uses the same language, and the user can change it.
"""
import re
import shutil
import subprocess
from pathlib import Path

from . import config, layout
from .config import ConfigError
from .i18n import L
from .runner import OUTPUT_DIRS

STOPWORDS = {
    "Deutsch": set("der die das und ist nicht mit für auf eine ein einer den dem von zu wird werden sich auch "
                   "oder wenn dann bei aus nach wir sind kann im zum zur".split()),
    "English": set("the and is of to in that for with are this be on as by an we can if then from it which "
                   "or not at".split()),
}
WORD_RE = re.compile(r"[a-zäöüß]+")
MIN_HITS, MARGIN = 50, 1.5
MAX_FILES, MAX_PAGES = 8, 5


def detect(text: str) -> str | None:
    """"Deutsch", "English", or None when there is too little text or no clear winner."""
    words = WORD_RE.findall(text.lower())
    hits = {lang: sum(w in sw for w in words) for lang, sw in STOPWORDS.items()}
    (best, n1), (_, n2) = sorted(hits.items(), key=lambda kv: -kv[1])
    return best if n1 >= MIN_HITS and n1 >= MARGIN * max(n2, 1) else None


def _text(pdf: Path) -> str:
    md = pdf.parent / "_md" / (pdf.stem + ".md")
    if md.is_file():
        return md.read_text(encoding="utf-8", errors="ignore")[:200_000]
    exe = shutil.which("pdftotext")
    if not exe:
        return ""
    r = subprocess.run([exe, "-l", str(MAX_PAGES), "-enc", "UTF-8", str(pdf), "-"],
                       capture_output=True, text=True, errors="ignore", timeout=120)
    return r.stdout if r.returncode == 0 else ""


def lecture_pdfs(cfg: config.Config, c: config.Course) -> list[Path]:
    """Lecture PDFs of a course: the local Vorlesung folder, otherwise everything in the course's PFERD mirror."""
    root = cfg.vault / "Courses" / c.local_folder
    lay = layout.resolve(root, cfg.settings, c)
    local = sorted((root / lay.dirs["Vorlesung"]).glob("*.pdf")) if root.is_dir() else []
    if local:
        return local[:MAX_FILES]
    mirror = cfg.mirror / OUTPUT_DIRS["kit"] / cfg.semester / c.key
    return sorted(mirror.rglob("*.pdf"))[:MAX_FILES] if mirror.is_dir() else []


def set_note_language(table: Path, key: str, value: str, semester: str) -> None:
    """Insert or replace `note_language = "..."` in the [[course]] block with this key; revert if the table breaks."""
    old = table.read_text(encoding="utf-8")
    lines = old.split("\n")
    start = next((i for i, l in enumerate(lines) if re.fullmatch(rf'\s*key\s*=\s*"{re.escape(key)}"\s*(#.*)?', l)), None)
    if start is None:
        raise ConfigError(L(f"课程表里没有 key = \"{key}\"", f"no course with key = \"{key}\" in the course table"))
    end = next((i for i in range(start + 1, len(lines)) if re.match(r"\s*\[", lines[i])), len(lines))
    line = f'note_language = "{value}"'
    hit = next((i for i in range(start, end) if re.match(r"\s*note_language\s*=", lines[i])), None)
    if hit is not None:
        lines[hit] = line
    else:
        after = next((i for i in range(start, end) if re.match(r"\s*local_folder\s*=", lines[i])), start)
        lines.insert(after + 1, line)
    table.write_text("\n".join(lines), encoding="utf-8")
    try:
        config.parse_course_table(config.tomllib.loads(table.read_text(encoding="utf-8")), semester, table.name)
    except (ConfigError, config.tomllib.TOMLDecodeError):
        table.write_text(old, encoding="utf-8")
        raise


def language(vault: Path, args) -> int:
    cfg = config.load(vault, args.semester, require_local=False)
    course = next((c for c in cfg.courses if c.key == args.key), None)
    if course is None:
        raise ConfigError(L(f"课程表里没有 key = \"{args.key}\"", f"no course with key = \"{args.key}\" in the course table"))
    value = args.set
    if not value:
        pdfs = lecture_pdfs(cfg, course)
        value = detect("\n".join(_text(p) for p in pdfs))
        if value is None:
            print(L(f"{course.key}：判断不出讲义语言（找到 {len(pdfs)} 份讲义 PDF）。请用 --set <语言> 指定，如 --set Deutsch",
                    f"{course.key}: cannot tell the lecture language ({len(pdfs)} lecture PDFs found). "
                    f"Set it with --set <language>, e.g. --set Deutsch"))
            return 1
    table = cfg.root / "courses" / f"{cfg.semester}.toml"
    set_note_language(table, course.key, value.strip(), cfg.semester)
    how = L("手动指定", "set by hand") if args.set else L("按讲义判断", "detected from the lecture slides")
    print(L(f"{course.key}：笔记语言 = {value.strip()}（{how}），已写入 {table.name}",
            f"{course.key}: note language = {value.strip()} ({how}), written to {table.name}"))
    return 0
