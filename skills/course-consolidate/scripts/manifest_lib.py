"""Shared logic for the source manifest: course directory layout, PDF scanning, reading/writing and status computation."""
import datetime
import hashlib
import json
import os
import re
import tempfile
import unicodedata
from pathlib import Path

from i18n import L

DEFAULT_DIRS = {"Vorlesung": "Vorlesung", "Uebung": "Uebung/Original", "Altklausur": "Altklausur/Original"}
DERIVED_RE = re.compile(r"^(_txt|_md|_img|_scratch_img|.*_img|\..*)$")


class ManifestError(Exception):
    """Usage or data error: the command line exits with code 2."""


def fold(name: str) -> str:
    return unicodedata.normalize("NFC", name).casefold()


def ci_matches(base: Path, rel: str) -> list[str]:
    """Match existing directories segment by segment, case-insensitively; return all real spellings (relative to base)."""
    found = [""]
    for seg in Path(rel).parts:
        nxt = []
        for prefix in found:
            d = base / prefix
            if d.is_dir():
                nxt += [(Path(prefix) / e.name).as_posix() for e in sorted(d.iterdir())
                        if e.is_dir() and not e.is_symlink() and fold(e.name) == fold(seg)]
        found = nxt
    return found


def _rel_ok(v) -> bool:
    return (isinstance(v, str) and v.strip() == v and v not in ("", ".") and not v.startswith(("/", "."))
            and "\\" not in v and ".." not in Path(v).parts)


def validate_dirs(dirs) -> dict:
    cats = ("Vorlesung", "Uebung", "Altklausur")
    if not isinstance(dirs, dict):
        raise ManifestError(L("--dirs 必须是 JSON 对象", "--dirs must be a JSON object"))
    for k, v in dirs.items():
        if k == "extra":
            if not isinstance(v, dict) or not all(_rel_ok(ek) and ev in cats for ek, ev in v.items()):
                raise ManifestError(L(f"--dirs extra 必须是 {{相对路径: {'/'.join(cats)}}}：{v!r}",
                                      f"--dirs extra must be {{relative path: {'/'.join(cats)}}}: {v!r}"))
        elif k not in cats or not _rel_ok(v):
            raise ManifestError(L(f"--dirs 的键必须是 {cats} 或 extra，值必须是相对路径：{k!r}={v!r}",
                                  f"--dirs keys must be {cats} or extra and values must be relative paths: {k!r}={v!r}"))
    return dirs


def eligible(p: Path) -> bool:
    """Whether this is a regular PDF that is counted: not a symlink, hidden file or *.ilias-tmp."""
    n = p.name
    return (not p.is_symlink() and p.is_file() and not n.startswith(".") and not n.endswith(".ilias-tmp")
            and n.lower().endswith(".pdf"))


def _raise(e: OSError):
    raise e


def category_map(root: Path, dirs: dict | None) -> list[tuple[tuple[str, ...], str]]:
    spec = {**DEFAULT_DIRS, **{k: v for k, v in (dirs or {}).items() if k != "extra"}}
    pairs = [(rel, cat) for cat, rel in spec.items()] + list(((dirs or {}).get("extra") or {}).items())
    out = []
    for rel, cat in pairs:
        for real in ci_matches(root, rel):
            out.append((Path(real).parts, cat))
    return sorted(out, key=lambda x: -len(x[0]))


def category_of(rel: str, cmap: list) -> str:
    parts = Path(rel).parts
    if parts and fold(parts[0]) == "_neu":
        return "_neu"
    for prefix, cat in cmap:
        if parts[:len(prefix)] == prefix and len(parts) > len(prefix):
            return cat
    return "其他"


def sha256_of(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def scan(root: Path, dirs: dict | None = None) -> dict[str, dict]:
    """All PDFs under the course directory (recursive), skipping derived/hidden directories, _neu/, hidden files, *.ilias-tmp and symlinks."""
    cmap = category_map(root, dirs)
    out = {}
    for cur, dnames, fnames in os.walk(root, onerror=_raise):
        rel_dir = Path(cur).relative_to(root)
        dnames[:] = sorted(d for d in dnames if not DERIVED_RE.fullmatch(d) and not os.path.islink(Path(cur, d))
                           and not (rel_dir == Path(".") and fold(d) == "_neu"))
        for f in sorted(fnames):
            p = Path(cur, f)
            if eligible(p):
                rel = (rel_dir / f).as_posix()
                out[rel] = {"sha256": sha256_of(p), "size": p.stat().st_size, "category": category_of(rel, cmap)}
    return dict(sorted(out.items()))


def find_complete(root: Path, explicit: str | None) -> str | None:
    if explicit is not None:
        if (not explicit.endswith(".md") or explicit.startswith(".") or "/" in explicit or "\\" in explicit
                or not (root / explicit).is_file()):
            raise ManifestError(L(f"--complete {explicit!r} 不是课程根目录下的 .md 文件", f"--complete {explicit!r} is not an .md file in the course root"))
        return explicit
    found = sorted(p.name for p in root.glob("*_complete.md")
                   if p.is_file() and not p.name.startswith(".") and ".backup" not in p.name)
    if len(found) > 1:
        raise ManifestError(L(f"{root} 有多份 _complete.md：{found}；请用 --complete 指定", f"{root} has several _complete.md files: {found}; specify one with --complete"))
    return found[0] if found else None


def manifest_path(root: Path, complete_md: str) -> Path:
    return root / (complete_md[:-3] + ".sources.json")


def today() -> str:
    return datetime.date.today().isoformat()


def load(path: Path) -> dict | None:
    if not path.exists():
        return None
    try:
        m = json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, UnicodeDecodeError) as e:
        raise ManifestError(L(f"manifest 损坏：{path}：{e}", f"manifest is corrupt: {path}: {e}")) from None
    if not (isinstance(m, dict) and type(m.get("schema")) is int and m["schema"] == 1
            and isinstance(m.get("sources"), list) and isinstance(m.get("excluded"), list)
            and all(isinstance(s, dict) and isinstance(s.get("path"), str) and s["path"]
                    and isinstance(s.get("sha256"), str) and s["sha256"] for s in m["sources"] + m["excluded"])):
        raise ManifestError(L(f"manifest 格式不符：{path}", f"manifest has the wrong format: {path}"))
    return m


def save(path: Path, m: dict) -> None:
    m["updated_at"] = datetime.datetime.now().astimezone().isoformat(timespec="seconds")
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(json.dumps(m, ensure_ascii=False, indent=2) + "\n")
        os.chmod(tmp, 0o644)
        os.replace(tmp, path)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise


def bootstrap(complete_md: str, current: dict) -> dict:
    return {"schema": 1, "complete_md": complete_md, "baseline": "bootstrap",
            "baseline_note": L(f"{today()} 按当时文件集建立（假设现有 _complete.md 已并入这些文件）",
                              f"{today()} created from the file set at that time (assumes the existing _complete.md already includes these files)"),
            "updated_at": None,
            "sources": [{"path": p, "category": v["category"], "sha256": v["sha256"], "size": v["size"],
                         "recorded": today(), "mode": "bootstrap", "sections": []} for p, v in current.items()],
            "excluded": []}


def status(root: Path, m: dict, current: dict) -> dict:
    known = {s["path"]: s["sha256"] for s in m["sources"]}
    excluded = {e["path"]: e["sha256"] for e in m["excluded"]}
    gone = {p: sha for p, sha in known.items() if p not in current}
    res = {"new": [], "changed": [], "removed": [], "renamed": [], "unchanged": 0, "excluded": 0}
    for path, v in current.items():
        sha = v["sha256"]
        if excluded.get(path) == sha:
            res["excluded"] += 1
        elif path not in known:
            q = next((q for q, s in sorted(gone.items()) if s == sha), None)
            if q is None:
                res["new"].append(path)
            else:
                res["renamed"].append({"from": q, "to": path})
                del gone[q]
        elif known[path] != sha:
            res["changed"].append({"path": path, "old_sha": known[path], "sha256": sha})
        else:
            res["unchanged"] += 1
    res["removed"] = sorted(gone)
    res["neu_pending"] = sum(1 for d in ci_matches(root, "_neu") for p in (root / d).iterdir()
                             if not p.is_symlink() and p.is_file() and not p.name.startswith(".")
                             and not p.name.endswith(".ilias-tmp"))
    res["stale"] = bool(res["new"] or res["changed"] or res["removed"] or res["renamed"])
    return res


def _require(current: dict, rel: str) -> dict:
    if rel not in current:
        raise ManifestError(L(f"{rel!r} 不是该课统计范围内的 PDF（相对课程目录、POSIX 分隔符）",
                            f"{rel!r} is not a PDF counted for this course (use a path relative to the course directory with POSIX separators)"))
    return current[rel]


def record(m: dict, current: dict, files: list[str], sections: list[str] | None, mode: str) -> None:
    by_path = {s["path"]: s for s in m["sources"]}
    checked = [(rel, _require(current, rel)) for rel in files]
    for rel, v in checked:
        old = by_path.get(rel, {})
        entry = {"path": rel, "category": v["category"], "sha256": v["sha256"], "size": v["size"],
                 "recorded": today(), "mode": mode,
                 "sections": list(sections) if sections is not None else old.get("sections", [])}
        if rel in by_path:
            m["sources"][m["sources"].index(old)] = entry
        else:
            m["sources"].append(entry)
        by_path[rel] = entry
    m["excluded"] = [e for e in m["excluded"] if e["path"] not in files]
    m["sources"].sort(key=lambda s: s["path"])
    m["baseline"] = "consolidate"


def exclude(m: dict, current: dict, rel: str, reason: str) -> None:
    v = _require(current, rel)
    m["excluded"] = [e for e in m["excluded"] if e["path"] != rel]
    m["excluded"].append({"path": rel, "sha256": v["sha256"], "reason": reason, "recorded": today()})
    m["excluded"].sort(key=lambda e: e["path"])


def resolve(m: dict, st: dict, current: dict, prune: bool, renames: bool) -> list[str]:
    done = []
    if renames:
        for r in st["renamed"]:
            src = next(s for s in m["sources"] if s["path"] == r["from"])
            src["path"], src["category"] = r["to"], current[r["to"]]["category"]
            done.append(L(f"改名：{r['from']} → {r['to']}", f"renamed: {r['from']} -> {r['to']}"))
    if prune:
        gone = set(st["removed"])
        for s in [s for s in m["sources"] if s["path"] in gone]:
            m.setdefault("removed_log", []).append({"path": s["path"], "sha256": s["sha256"], "removed": today()})
            done.append(L(f"移除：{s['path']}", f"removed: {s['path']}"))
        m["sources"] = [s for s in m["sources"] if s["path"] not in gone]
    m["sources"].sort(key=lambda s: s["path"])
    return done


def find_old(m: dict, rel: str, archive: Path) -> list[Path]:
    src = next((s for s in m["sources"] if s["path"] == rel), None)
    if src is None:
        raise ManifestError(L(f"{rel!r} 不在 manifest 里，没有可对照的旧版", f"{rel!r} is not in the manifest, so there is no old version to compare with"))
    if not archive.is_dir():
        return []
    return sorted(p for p in archive.rglob("*") if p.is_file() and not p.is_symlink()
                  and sha256_of(p) == src["sha256"])
