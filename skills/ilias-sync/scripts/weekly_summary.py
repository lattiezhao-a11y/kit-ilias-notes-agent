#!/usr/bin/env python3
"""Write this week's change summary `<changes_dir>/latest.md`, so programs that read the vault see first which courses changed.

Usage (standard library only, run in the vault root or pass --vault):
    python3 weekly_summary.py [--vault <vault>] [--since YYYY-MM-DD] [--date YYYY-MM-DD]

Content:
- Courses with changes committed in git this week (default: last 7 days), and which note/question-bank files changed in each;
- A link to each course's change list `<changes_dir>/<date>_<course>.md` for the week;
- A link to the latest sync report.
Reads only git and files, never changes notes; latest.md is rewritten whole each time.
"""
import argparse
import datetime
import re
import subprocess
import sys
import tomllib
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from isync import links  # noqa: E402
from isync.i18n import L  # noqa: E402

_SKILL = Path(__file__).resolve().parents[1]
_VAULT_CFG = _SKILL.parents[2] / ".claude" / "skills" / "ilias-sync" / "settings.toml"
# Configuration lives in <vault>/.claude/skills/ilias-sync, also when this runs from the .agents copy (Codex).
SETTINGS = _VAULT_CFG if _VAULT_CFG.exists() else _SKILL / "settings.toml"
NOTE_RE = re.compile(r"^Courses/([^/]+)/(.+\.md)$")


def changed_files(vault: Path, since: str) -> dict[str, set[str]]:
    out = subprocess.run(["git", "-C", str(vault), "log", f"--since={since} 00:00", "--name-only", "--pretty=format:"],
                         capture_output=True, text=True, encoding="utf-8", errors="replace", check=True).stdout
    per: dict[str, set[str]] = defaultdict(set)
    for line in out.splitlines():
        m = NOTE_RE.match(line.strip().strip('"'))
        if m and "/_md/" not in line and (vault / line.strip()).exists():
            per[m.group(1)].add(m.group(2))
    return per


def _settings(settings_path: Path) -> dict:
    try:
        return tomllib.loads(settings_path.read_text(encoding="utf-8"))
    except (OSError, tomllib.TOMLDecodeError):
        return {}


def dirs(settings_path: Path = SETTINGS) -> tuple[str, str]:
    """(changes_dir, report_dir) from settings.toml [paths], relative to the vault."""
    paths = _settings(settings_path).get("paths", {})
    return paths.get("changes_dir", "ilias-sync/changes"), paths.get("report_dir", "ilias-sync/reports")


def build(vault: Path, since: str, today: str, settings_path: Path = SETTINGS) -> str:
    per = changed_files(vault, since)
    changes_dir, report_dir = dirs(settings_path)
    lists = sorted((vault / changes_dir).glob("*_*.md"))
    reports = sorted((vault / report_dir).glob("*_apply.md"))
    style = _settings(settings_path).get("link_style", "markdown")

    def ln(path: Path) -> str:  # latest.md lives in changes_dir
        return links.link(style, path.relative_to(vault).as_posix(), changes_dir, None if style == "obsidian" else path.stem)
    lines = [L(f"# 本周变化摘要 · {today}", f"# Weekly change summary · {today}"), "",
             L(f"> 自动生成（{since} 起的提交）。读 vault 的程序请先看这里，只重新导入下面列出的课程。", f"> Generated automatically (commits since {since}). Programs that read the vault should look here first and re-import only the courses listed below."), ""]
    if reports:
        lines += [L(f"最近一次同步报告：{ln(reports[-1])}", f"Latest sync report: {ln(reports[-1])}"), ""]
    if not per:
        lines.append(L("本周没有课程笔记或题库变化。", "No course note or question-bank changes this week."))
    for course in sorted(per):
        cl = [p for p in lists if p.stem.split("_", 1)[0] >= since and p.stem.split("_", 1)[1] == course]
        lines.append(f"## {course}")
        lines += [L(f"- 改动清单：{ln(p)}", f"- Change list: {ln(p)}") for p in cl]
        lines += [f"- `{f}`" for f in sorted(per[course])]
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=L("生成本周变化摘要 `<changes_dir>/latest.md`，给读 vault 的程序先看「哪些课变了」。", __doc__.splitlines()[0]))
    ap.add_argument("--vault", default=".")
    today = datetime.date.today()
    ap.add_argument("--since", default=(today - datetime.timedelta(days=7)).isoformat())
    ap.add_argument("--date", default=today.isoformat())
    a = ap.parse_args(argv)
    vault = Path(a.vault)
    out = vault / dirs()[0] / "latest.md"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(build(vault, a.since, a.date), encoding="utf-8")
    print(L(f"已写 {out.relative_to(vault).as_posix()}", f"Wrote {out.relative_to(vault).as_posix()}"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
