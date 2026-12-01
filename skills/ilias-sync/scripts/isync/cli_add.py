"""add command: the user gives only a course name; find the newest edition in "My Courses", add it to Favoriten, write the course table, create the local folder if needed."""
import argparse
import datetime
import difflib
import json
import re
import sys
from pathlib import Path

from .i18n import L
from . import config, edition, ilias_web, pferd_report
from .cli_pferd import explain, lock_and_render, run_id
from .config import ConfigError
from .names import name_key, safe_filename
from .runner import OUTPUT_DIRS, run_pferd

EXIT_FAIL = 1


def short_title(title: str) -> str:
    t = re.sub(r"^\s*\d+\s*[–-]\s*", "", title)
    t = re.sub(r"\s*[–(-]?\s*\b(?:WS|SS|WiSe|SoSe)\s*\d{2,4}(?:[/-]\d{2,4})?\)?\s*$", "", t)
    return t.strip(" –-") or title


def _matches(query: str, title: str) -> bool:
    q, t = name_key(query), name_key(short_title(title))
    return bool(q) and (q in t or all(tok in t.split() for tok in q.split()))


def pick(query: str, members: list[tuple[str, int]], cookies: str) -> tuple[str, int, str | None]:
    """Pick the newest edition of one course (semester mark in title or course page, then larger ref_id); report ambiguity if different courses match."""
    hits = [(t, r) for t, r in members if _matches(query, t)]
    if not hits:
        raise ConfigError(L(f"「我的课程」里没有和「{query}」对应的课；需要先加入这门 ILIAS 课程", f"No course matching \"{query}\" in \"My Courses\"; join this ILIAS course first"))
    groups = {}
    for t, r in hits:
        groups.setdefault(name_key(short_title(t)), []).append((t, r))
    if len(groups) > 1:
        names = L("；", "; ").join(sorted({short_title(t) for t, _ in hits}))
        raise ConfigError(L(f"「{query}」对应多门不同的课：{names}。请说得更具体", f"\"{query}\" matches several different courses: {names}. Be more specific"))
    best = None
    for t, r in next(iter(groups.values())):
        ed = edition.edition_of_title(t) or edition.dom(edition.Counter(edition.tokens(ilias_web.course_page(r, cookies))))
        key = (edition.order(ed) if ed else (0, 0), r)
        if best is None or key > best[0]:
            best = (key, t, r, ed)
    return best[1], best[2], best[3]


STOPWORDS = {"der", "die", "das", "und", "in", "fur", "fuer", "of", "the", "and", "for", "to"}


def _initials(key: str) -> str:
    return "".join(w[0] for w in key.split() if w not in STOPWORDS and not w.isdigit())


def local_folder(vault: Path, query: str, title: str) -> tuple[str, bool]:
    """Find an existing local folder by priority: matches the name the user gave > start of the course title > abbreviation > similarity; create a new one only if none match."""
    courses = vault / "Courses"
    names = sorted(p.name for p in courses.iterdir() if p.is_dir()) if courses.is_dir() else []
    q, t = name_key(query), name_key(short_title(title))
    rules = [
        lambda k: k == q or k == t,
        lambda k: bool(q) and (k in q or q in k),
        lambda k: bool(t) and (t.startswith(k) or k.startswith(t)),
        lambda k: len(k) >= 2 and k.replace(" ", "") in {_initials(q), _initials(t)},
    ]
    for rule in rules:
        hits = [n for n in names if name_key(n) and rule(name_key(n))]
        if len(hits) == 1:
            return hits[0], False
    words = [x for x in (q, t) if x] + [w for w in (q + " " + t).split() if len(w) >= 5]
    scored = max(((max(difflib.SequenceMatcher(None, name_key(n), x).ratio() for x in words), n) for n in names),
                 default=(0, None)) if words else (0, None)
    if scored[0] >= 0.75:
        return scored[1], False
    return safe_filename(short_title(title)), True


def same_title(a: str, b: str) -> bool:
    """Whether an ILIAS title and a PFERD directory name are the same course: PFERD replaces / with -, and whitespace may differ."""
    def norm(x: str) -> str:
        return re.sub(r"\s+", " ", x.replace("/", "-")).strip().casefold()
    return norm(a) == norm(b)

def append_course(root: Path, semester: str, key: str, aliases: list[str], folder: str, title: str) -> None:
    table = root / "courses" / f"{semester}.toml"
    old = table.read_text(encoding="utf-8")
    block = (f'\n[[course]]\nkey          = "{key}"\naliases      = {json.dumps(aliases, ensure_ascii=False)}\n'
             f'local_folder = {json.dumps(folder, ensure_ascii=False)}\nenabled      = true\nmode         = "dry-run"\n'
             f'added        = {datetime.date.today().isoformat()}\n\n  [[course.source]]\n'
             f'  title = {json.dumps(title, ensure_ascii=False)}\n  dir   = "main"\n')
    table.write_text(old.rstrip("\n") + "\n" + block, encoding="utf-8")
    try:
        config.parse_course_table(config.tomllib.loads(table.read_text(encoding="utf-8")), semester, table.name)
    except (ConfigError, config.tomllib.TOMLDecodeError):
        table.write_text(old, encoding="utf-8")
        raise


def unique_key(query: str, taken: set[str]) -> str:
    base = re.sub(r"[^a-z0-9]+", "-", name_key(query)).strip("-") or "course"
    key, n = base, 2
    while key in taken:
        key, n = f"{base}-{n}", n + 1
    return key


def discover_titles(cfg, cfg_path: Path) -> list[str]:
    r = run_pferd(cfg, "discover", cfg_path, run_id())
    if not r.ok:
        raise ilias_web.WebError(explain(r))
    return pferd_report.top_titles(pferd_report.load_report(cfg.mirror / OUTPUT_DIRS["discover"] / ".report"))


def add(vault: Path, args: argparse.Namespace) -> int:
    cfg = config.load(vault, args.semester)
    cfg_path, lock = lock_and_render(vault, cfg, [c for c in cfg.courses if c.enabled])
    try:
        with lock:
            fav = discover_titles(cfg, cfg_path)
            cookies = ilias_web.cookie_header(cfg.mirror)
            title, ref, ed = pick(args.name, ilias_web.memberships(cookies), cookies)
            if any(same_title(title, s.title) for c in cfg.courses for s in c.sources):
                print(L(f"已在课程表里：{title}", f"Already in the course table: {title}"))
                return 0
            if not any(same_title(title, f) for f in fav):
                ilias_web.add_to_favorites(ref, ilias_web.course_page(ref, cookies), cookies)
                fav = discover_titles(cfg, cfg_path)
            match = [f for f in fav if same_title(title, f)]
            if not match:
                raise ilias_web.WebError(L(f"已请求加入收藏，但 Favoriten 里仍找不到「{title}」", f"Favorite was requested, but \"{title}\" is still not in Favoriten"))
            title = match[0]  # the course table stores the title PFERD sees, so sync can match on it
    except ilias_web.WebError as e:
        print(L(f"加课失败：{e}", f"Adding the course failed: {e}"), file=sys.stderr)
        return EXIT_FAIL
    folder, created = local_folder(vault, args.name, title)
    key = unique_key(args.name, {c.key for c in cfg.courses})
    append_course(cfg.root, cfg.semester, key, sorted({args.name, short_title(title)}), folder, title)
    if created:
        (vault / "Courses" / folder).mkdir(parents=True)
    print(L(f"{args.name} → ILIAS「{title}」（crs {ref}，{ed or '学期未识别'}）→ Courses/{folder}"
            f"{'（新建）' if created else ''}；课程表 key = {key}，mode = dry-run",
            f"{args.name} -> ILIAS \"{title}\" (crs {ref}, {ed or 'semester not recognised'}) -> Courses/{folder}"
            f"{' (new)' if created else ''}; course table key = {key}, mode = dry-run"))
    return 0
