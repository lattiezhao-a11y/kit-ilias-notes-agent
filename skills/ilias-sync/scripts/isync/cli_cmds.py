"""Subcommands that do not change the vault: status."""
import argparse
from pathlib import Path

from .i18n import L
from . import config


def status(vault: Path, args: argparse.Namespace) -> int:
    cfg = config.load(vault, args.semester, require_local=False)
    print(L(f"学期 {cfg.semester}：课程表 {cfg.root / 'courses' / (cfg.semester + '.toml')}", f"Semester {cfg.semester}: course table {cfg.root / 'courses' / (cfg.semester + '.toml')}"))
    if not cfg.courses:
        print(L("（课程表为空，先加课）", "(course table is empty, add a course first)"))
    for c in cfg.courses:
        here = L("存在", "exists") if (vault / "Courses" / c.local_folder).is_dir() else L("不存在", "missing")
        flag = L("启用", "enabled") if c.enabled else L("停用", "disabled")
        lang = c.note_language or L("（用全局设置）", "(global setting)")
        print(L(f"- {c.key}：Courses/{c.local_folder}（{here}），{c.mode}，{flag}，笔记语言 {lang}",
                f"- {c.key}: Courses/{c.local_folder} ({here}), {c.mode}, {flag}, note language {lang}"))
        for s in c.sources:
            print(L(f"    来源 {s.dir}：{s.title}", f"    source {s.dir}: {s.title}"))
    return 0
