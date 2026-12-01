"""Semester edition detection: semester marks in lecture first pages/footers and in course titles, used to tell whether a course moved to a new edition."""
import json
import re
import shutil
import subprocess
from collections import Counter
from pathlib import Path

from .i18n import L
from .config import ConfigError
from .pferd_cfg import write_private

SS_RE = re.compile(r"\b(?:Sommersemester|SoSe|SS|ST|Summer\s*Term)\s*'?((?:19|20)\d{2}|\d{2})\b", re.I)
WS_RE = re.compile(r"\b(?:Wintersemester|WiSe|WS|WT|Winter\s*Term)\s*'?((?:19|20)\d{2}|\d{2})"
                   r"(?:\s*/\s*'?(?:(?:19|20)\d{2}|\d{2})|(?<=\d)\d{2})?\b", re.I)


def _year(y: str) -> int:
    return int(y) if len(y) == 4 else 2000 + int(y)


def tokens(text: str) -> list[str]:
    found = [(m.start(), f"SS{_year(m.group(1))}") for m in SS_RE.finditer(text)]
    found += [(m.start(), f"WS{_year(m.group(1))}") for m in WS_RE.finditer(text)]
    return [t for _, t in sorted(found)]


def order(token: str) -> tuple[int, int]:
    return int(token[2:]), 0 if token.startswith("SS") else 1


def dom(counts: Counter) -> str | None:
    known = {k: v for k, v in counts.items() if k != "unknown"}
    if not known:
        return None
    return max(known, key=lambda k: (known[k], order(k)))


def edition_of_title(title: str) -> str | None:
    return dom(Counter(tokens(title)))


def enabled(settings: dict) -> bool:
    v = settings.get("edition", {}).get("enabled") if isinstance(settings.get("edition"), dict) else None
    if type(v) is not bool:
        raise ConfigError(L(f"settings.toml：[edition].enabled = {v!r}，应为 true/false", f"settings.toml: [edition].enabled = {v!r}, expected true/false"))
    return v


def edition_of_pdf(path: Path) -> str:
    exe = shutil.which("pdftotext")
    if exe is None:
        return "unknown"
    try:
        r = subprocess.run([exe, "-q", "-f", "1", "-l", "2", str(path), "-"], stdin=subprocess.DEVNULL,
                           capture_output=True, text=True, errors="replace", timeout=10)
    except subprocess.TimeoutExpired:
        return "unknown"
    return (dom(Counter(tokens(r.stdout))) or "unknown") if r.returncode == 0 else "unknown"


class Cache:
    """sha256 -> token, stored on the mirror side at MIRROR/state/edition_cache.json (also written in dry-run)."""

    def __init__(self, mirror: Path):
        self.path = mirror / "state" / "edition_cache.json"
        self.data: dict[str, str] = {}
        if self.path.exists():
            try:
                raw = json.loads(self.path.read_text(encoding="utf-8"))
            except (json.JSONDecodeError, UnicodeDecodeError):
                raw = None
            if isinstance(raw, dict) and all(isinstance(k, str) and isinstance(v, str) for k, v in raw.items()):
                self.data = raw
        self.dirty = False

    def get(self, sha: str, path: Path) -> str:
        if sha not in self.data:
            self.data[sha] = edition_of_pdf(path)
            self.dirty = True
        return self.data[sha]

    def save(self) -> None:
        if self.dirty:
            write_private(self.path, json.dumps(self.data, indent=0, sort_keys=True))
            self.dirty = False


def course_edition(local: list[tuple[str, Path]], remote: list[tuple[str, Path]], titles: list[str],
                   cache: Cache | None) -> dict:
    """local/remote are (sha256, path) of Vorlesung-type PDFs; cache = None means do not read PDFs ([edition].enabled = false)."""
    loc = Counter(cache.get(s, p) for s, p in local) if cache else Counter()
    rem = Counter(cache.get(s, p) for s, p in remote) if cache else Counter()
    title = dom(Counter(t for x in titles for t in tokens(x)))
    new, old = dom(rem) or title, dom(loc)
    return {"local": dict(sorted(loc.items())), "remote": dict(sorted(rem.items())), "title": title,
            "dominant_local": old, "dominant_remote": new,
            "switched": bool(new and old and order(new) > order(old))}
