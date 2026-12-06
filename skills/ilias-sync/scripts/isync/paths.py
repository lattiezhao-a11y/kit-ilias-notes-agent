"""Derive VAULT and the config root: whether started from the .claude or the .agents copy, the config is read from the .claude one."""
import os
from pathlib import Path

from .i18n import L

LOCALCFG = Path.home() / ".config" / "ilias-sync" / "local.toml"
VENV = Path.home() / ".local" / "share" / "ilias-sync" / "venv"
VENV_BIN = VENV / ("Scripts" if os.name == "nt" else "bin")


def find_vault(start: Path) -> Path:
    for d in [start, *start.parents]:
        if (d / ".claude").is_dir() or (d / ".agents").is_dir():
            return d
    raise FileNotFoundError(L(f"从 {start} 向上找不到包含 .claude 或 .agents 的 vault 根目录", f"No vault root containing .claude or .agents found above {start}"))


def script_vault() -> Path:
    return find_vault(Path(__file__).resolve().parent)


def config_root(vault: Path) -> Path:
    return vault / ".claude" / "skills" / "ilias-sync"


def mirror_problems(vault: Path, mirror: Path) -> list[str]:
    """Pre-run checks 1 and 3: mirror and vault do not contain each other, and mirror subdirectories are not symlinks."""
    m, v = mirror.resolve(), vault.resolve()
    out = []
    if m.is_relative_to(v) or v.is_relative_to(m):
        out.append(L(f"镜像 {mirror}（解析为 {m}）与 vault {v} 互相包含；镜像必须在 vault 之外", f"Mirror {mirror} (resolved to {m}) and vault {v} contain each other; the mirror must be outside the vault"))
    for sub in ("pferd", "discover", "state"):
        if (mirror / sub).is_symlink():
            out.append(L(f"{mirror / sub} 是符号链接，拒绝使用", f"{mirror / sub} is a symlink, refusing to use it"))
    return out
