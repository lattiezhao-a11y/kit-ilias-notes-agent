"""Builders for test directory trees: fake vault / fake mirror (all in temp dirs)."""
import tomllib
from pathlib import Path

from isync.config import Course, Source

_HERE = Path(__file__).resolve().parents[1]
_VAULT_CFG = _HERE.parents[2] / ".claude" / "skills" / "ilias-sync"
# The skill directory that holds settings.toml and courses/: this one, or the vault's .claude copy
# when the tests run from the .agents copy (configuration lives only in .claude).
CFG_DIR = _HERE if (_HERE / "settings.toml").exists() else _VAULT_CFG
_S = tomllib.loads((CFG_DIR / "settings.toml").read_text(encoding="utf-8"))["paths"]
REPORT_DIR = _S["report_dir"].rstrip("/") + "/"   # as configured in this skill's settings.toml
ARCHIVE_DIR = _S["archive_dir"].rstrip("/") + "/"


def make_files(root: Path, files: dict[str, bytes | str]) -> None:
    for rel, data in files.items():
        p = root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(data.encode() if isinstance(data, str) else data)


def course(key="algo", folder="Algo", dirs=None, sources=(("Algorithmen I", "main"),), mode="dry-run"):
    return Course(key, [key], folder, True, mode, [Source(t, d) for t, d in sources], None, dirs or {})


ALGO_TABLE = '''schema = 1
semester = "WS2026"

[[course]]
key = "algo"
aliases = ["Algo"]
local_folder = "Algo"
enabled = true
mode = "dry-run"
  [[course.source]]
  title = "Algorithmen I"
  dir = "main"
'''


def tree_hash(root: Path, skip: str | None = None) -> dict[str, bytes]:
    """{relative path: content} of all files under root; skip lists relative directory prefixes to exclude."""
    out = {}
    for p in sorted(root.rglob("*")):
        rel = p.relative_to(root).as_posix()
        if p.is_file() and not (skip and rel.startswith(skip)):
            out[rel] = p.read_bytes()
    return out
