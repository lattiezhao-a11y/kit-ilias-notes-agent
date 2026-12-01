"""File name normalization, fuzzy similarity and safe cleaning."""
import difflib
import hashlib
import re
import unicodedata
from collections import Counter

UMLAUTS = str.maketrans({"ä": "ae", "ö": "oe", "ü": "ue", "ß": "ss"})
COPY_MARK_RE = re.compile(r"(\s*\(\d+\)|\s*-\s*kopie|\s+copy)$")
NOISE_RE = re.compile(r"^(v\d+|rev\d*|neu|new|final|korrigiert|korr|corrected|update|updated|aktualisiert)$")
CONTROL_RE = re.compile(r"[\x00-\x1f\x7f]")
MAX_BYTES = 200


def _stem(filename: str) -> str:
    dot = filename.rfind(".")
    return filename[:dot] if dot > 0 else filename


def _ascii_digits(s: str) -> str:
    return "".join(str(unicodedata.digit(c)) if not c.isascii() and unicodedata.digit(c, None) is not None
                   else c for c in s)


def name_key(filename: str) -> str:
    s = _ascii_digits(unicodedata.normalize("NFKC", _stem(filename)).casefold().translate(UMLAUTS))
    prev = None
    while prev != s:
        prev, s = s, COPY_MARK_RE.sub("", s)
    s = re.sub(r"[\W_]+", " ", s).strip()
    out = []
    for tok in s.split():
        if NOISE_RE.fullmatch(tok):
            continue
        for part in re.findall(r"\d+|\D+", tok):
            out.append(str(int(part)) if part.isdecimal() else part)
    return " ".join(out)


def _digits(key: str) -> Counter:
    return Counter(t for t in key.split() if t.isdecimal())


def fuzzy_similar(a: str, b: str, threshold: float = 0.85) -> bool:
    if a == b or _digits(a) != _digits(b):
        return False
    return difflib.SequenceMatcher(None, a, b).ratio() >= threshold


def _short_hash(name: str) -> str:
    return hashlib.sha256(name.encode("utf-8", "surrogatepass")).hexdigest()[:8]


def _ext(cleaned: str) -> str:
    i = cleaned.rfind(".")
    return cleaned[i:] if 0 < i < len(cleaned) - 1 else ""


def _truncate(body: str, limit: int) -> str:
    return body.encode("utf-8")[:limit].decode("utf-8", "ignore")


def safe_filename(name: str) -> str:
    s = re.sub(r"[/\\:]", "-", unicodedata.normalize("NFC", CONTROL_RE.sub("", name)))
    prev = None
    while prev != s:
        prev, s = s, s.strip().strip(".")
    tag = _short_hash(name)
    if not s:
        return f"unnamed-{tag}"
    if len(s.encode("utf-8")) <= MAX_BYTES:
        return s
    ext = _ext(s)
    budget = MAX_BYTES - len(ext.encode("utf-8")) - len(tag) - 1
    if budget < 0:
        ext, budget = "", MAX_BYTES - len(tag) - 1
    return _truncate(s[:len(s) - len(ext)], budget).rstrip() + f"~{tag}{ext}"
