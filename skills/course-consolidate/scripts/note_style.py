#!/usr/bin/env python3
"""Which language to write a course's notes in, and which link style to use.

Usage (standard library only, run from the vault root):
    python3 note_style.py <course dir> [--vault .]

Reads <vault>/.claude/skills/ilias-sync/settings.toml and the course table of its active semester
(courses/<active_semester>.toml; the course is matched by local_folder = the course dir's name).

- note_language: `note_language` of the course in the course table, else the global `note_language` in settings.
  The global value "course" means "the course's own language": if the course has no `note_language` yet,
  run `ilias_sync.py language <key>` to detect it from the lecture slides, then run this again.
- link_style: `link_style` in settings, "markdown" (default) or "obsidian".
- style: the note style file to follow, <vault>/.claude/skills/course-consolidate/note-style.md if it exists,
  else this skill's styles/detailed.md; then `style_setup=needed` is printed too (the user has not chosen a style yet).

Output: `note_language=<value>`, `link_style=<value>`, `style=<path>`, `style_setup=needed` (no own style yet) and
`course_key=<key>` (when the course is in the table).
Exit codes: 0 resolved; 3 note language unknown (the reason and what to do are printed); 2 configuration problem.
"""
import argparse
import sys
import tomllib
from pathlib import Path

from i18n import L

LINK_STYLES = ("markdown", "obsidian")
DEFAULT_STYLE = Path(__file__).resolve().parents[1] / "styles" / "detailed.md"


def style_file(vault: Path) -> Path:
    own = vault / ".claude" / "skills" / "course-consolidate" / "note-style.md"
    return own if own.exists() else DEFAULT_STYLE


def _toml(path: Path) -> dict:
    return tomllib.loads(path.read_text(encoding="utf-8"))


def resolve(vault: Path, course_dir: Path) -> tuple[str | None, str, str | None, str]:
    """(note_language or None, link_style, course key or None, explanation)."""
    cfg = vault / ".claude" / "skills" / "ilias-sync"
    settings = _toml(cfg / "settings.toml")
    style = settings.get("link_style", "markdown")
    if style not in LINK_STYLES:
        raise ValueError(L(f"settings.toml：link_style = {style!r}，只能是 markdown 或 obsidian",
                           f"settings.toml: link_style = {style!r}, must be markdown or obsidian"))
    glob = settings.get("note_language", "course")
    sem = settings.get("active_semester")
    table = cfg / "courses" / f"{sem}.toml"
    course = None
    if sem and table.exists():
        course = next((c for c in _toml(table).get("course", []) if c.get("local_folder") == course_dir.name), None)
    key = course.get("key") if course else None
    if course and course.get("note_language"):
        return course["note_language"].strip(), style, key, L(f"课程表 {table.name}", f"course table {table.name}")
    if glob != "course":
        return glob, style, key, L("全局设置 note_language", "global note_language setting")
    if key:
        return None, style, key, L(
            f"全局设置是 \"course\"（按课程原语言），但课程表里这门课还没有 note_language："
            f"先运行 `ilias_sync.py language {key}` 从讲义识别，把结果告诉用户，再运行本脚本",
            f"The global setting is \"course\" (the course's own language) but this course has no note_language "
            f"in the course table yet: run `ilias_sync.py language {key}` to detect it from the lecture slides, "
            f"tell the user the result, then run this again")
    return None, style, None, L(
        f"全局设置是 \"course\"，但 {course_dir.name} 不在 {sem} 的课程表里：用讲义的主要语言写，并告诉用户你选了哪种语言",
        f"The global setting is \"course\" but {course_dir.name} is not in the {sem} course table: write in the main "
        f"language of the lecture slides and tell the user which language you chose")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=L("某门课的笔记语言和链接格式", __doc__.splitlines()[0]))
    ap.add_argument("course_dir")
    ap.add_argument("--vault", default=".")
    a = ap.parse_args(argv)
    try:
        lang, style, key, why = resolve(Path(a.vault).resolve(), Path(a.course_dir).resolve())
    except (OSError, tomllib.TOMLDecodeError, ValueError) as e:
        print(L(f"配置有问题：{e}", f"Configuration problem: {e}"), file=sys.stderr)
        return 2
    print(f"note_language={lang or '?'}")
    print(f"link_style={style}")
    sf = style_file(Path(a.vault).resolve())
    print(f"style={sf}")
    if sf == DEFAULT_STYLE:
        print("style_setup=needed")
    if key:
        print(f"course_key={key}")
    print(("# " if lang else "") + why, file=sys.stdout if lang else sys.stderr)
    return 0 if lang else 3


if __name__ == "__main__":
    sys.exit(main())
