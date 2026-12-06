"""Output language for messages and reports: "en" (default) or "zh".

Resolution order: environment variable STUDY_NOTES_LANG, then `language` in the skill's settings.toml
(see _candidates), then "en". Every user-facing string is written as
L("中文", "English") so both languages live next to each other in the code.
"""
import functools
import os
import sys
import tomllib
from pathlib import Path

SKILL_DIR = Path(__file__).resolve().parents[1]


def _candidates() -> list[Path]:
    """This skill's settings.toml; when running from .agents/skills (Codex), the vault's .claude/skills copy,
    which is where configuration lives; finally ilias-sync's settings (one language for both skills)."""
    vault_skills = SKILL_DIR.parents[2] / ".claude" / "skills"  # <vault>/.agents/skills/<skill> -> <vault>/.claude/skills
    return [SKILL_DIR / "settings.toml", vault_skills / SKILL_DIR.name / "settings.toml",
            vault_skills / "ilias-sync" / "settings.toml", SKILL_DIR.parent / "ilias-sync" / "settings.toml"]


if os.name == "nt":  # Windows consoles default to a legacy code page; messages contain umlauts and Chinese
    for _stream in (sys.stdout, sys.stderr):
        try:
            _stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass

LANGS = ("en", "zh")


@functools.cache
def _from_settings(path: Path) -> str | None:
    try:
        return tomllib.loads(path.read_text(encoding="utf-8")).get("language")
    except (OSError, tomllib.TOMLDecodeError):
        return None


def lang() -> str:
    value = os.environ.get("STUDY_NOTES_LANG") or next(
        (v for v in map(_from_settings, _candidates()) if v), None) or "en"
    return value if value in LANGS else "en"


def L(zh: str, en: str) -> str:
    """Return the string for the active language."""
    return zh if lang() == "zh" else en
