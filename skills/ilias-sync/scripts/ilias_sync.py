#!/usr/bin/env python3
"""ilias-sync command-line entry point: subcommand dispatch and exit code mapping."""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from isync.i18n import L  # noqa: E402
from isync import cli_add, cli_cmds, cli_pferd, doctor, lang_detect, paths, sync_flow  # noqa: E402
from isync.config import ConfigError  # noqa: E402
from isync.pferd_report import ReportError  # noqa: E402
from isync.runlock import LockBusy  # noqa: E402

EXIT_FAIL, EXIT_CONFIG, EXIT_BUSY = 1, 2, 4


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="ilias_sync.py", description=L("把 ILIAS 课程资料同步进 vault", "Sync ILIAS course material into the vault"))
    sub = p.add_subparsers(dest="cmd", required=True)
    st = sub.add_parser("status", help=L("打印课程表摘要", "Print a summary of the course table"))
    st.add_argument("--semester", help=L("使用非生效学期的课程表，如 SS2027", "Use the course table of a non-active semester, e.g. SS2027"))
    dr = sub.add_parser("doctor", help=L("环境与配置自检", "Self-check of environment and config"))
    dr.add_argument("--semester", help=L("使用非生效学期的课程表", "Use the course table of a non-active semester"))
    lg = sub.add_parser("login", help=L("在终端里登录一次，把密码存进系统 keyring", "Log in once in the terminal and store the password in the system keyring"))
    lg.add_argument("--semester", help=L("使用非生效学期的课程表", "Use the course table of a non-active semester"))
    dc = sub.add_parser("discover", help=L("列出 ILIAS Favoriten 里的课程标题", "List the course titles in ILIAS Favoriten"))
    dc.add_argument("--semester", help=L("使用非生效学期的课程表", "Use the course table of a non-active semester"))
    dc.add_argument("--json", action="store_true", help=L("机器可读输出", "Machine-readable output"))
    ad = sub.add_parser("add", help=L("按课名找到最新一届、加入 Favoriten 并写进课程表", "Find the newest edition by course name, add it to Favoriten and write it into the course table"))
    ad.add_argument("name", help=L("课名，如 Algo、Betriebssysteme", "Course name, e.g. Algo, Betriebssysteme"))
    ad.add_argument("--semester", help=L("写进哪个学期的课程表", "Which semester course table to write to"))
    lc = sub.add_parser("language", help=L("判断并写入一门课的笔记语言（按讲义）", "Detect and store a course's note language (from its lecture slides)"))
    lc.add_argument("key", help=L("课程表里的 key", "the course key in the course table"))
    lc.add_argument("--set", metavar="LANGUAGE", help=L("不判断，直接写入这个语言，如 Deutsch", "Do not detect; store this language, e.g. Deutsch"))
    lc.add_argument("--semester", help=L("使用非生效学期的课程表", "Use the course table of a non-active semester"))
    sy = sub.add_parser("sync", help=L("同步课程表里的课（不带 KEY = 全部启用的课）", "Sync the courses in the course table (without KEY = all enabled courses)"))
    sy.add_argument("keys", nargs="*", metavar="KEY")
    sy.add_argument("--dry-run", action="store_true", help=L("整次运行只出报告", "Only write the report for the whole run"))
    sy.add_argument("--no-fetch", action="store_true", help=L("不运行 PFERD，只比对镜像现状", "Do not run PFERD, only compare the current mirror"))
    sy.add_argument("--full-recheck", action="store_true", help=L("让 PFERD 重新下载全部文件", "Make PFERD download all files again"))
    sy.add_argument("--confirm-bulk-update", action="append", metavar="KEY", help=L("对该课放行批量更新", "Allow bulk updates for this course"))
    sy.add_argument("--reimport-dismissed", action="store_true", help=L("重新导入曾被删除的文件", "Import files that were deleted earlier again"))
    sy.add_argument("--semester", help=L("使用非生效学期的课程表", "Use the course table of a non-active semester"))
    sy.add_argument("--verbose-json", action="store_true", help=L("JSON 报告里逐条写出 identical", "Write every identical entry in the JSON report"))
    sy.add_argument("--vault", help=argparse.SUPPRESS)
    sy.add_argument("--mirror", help=argparse.SUPPRESS)
    return p


COMMANDS = {"status": cli_cmds.status, "doctor": doctor.doctor,
            "login": cli_pferd.login, "discover": cli_pferd.discover, "sync": sync_flow.sync, "add": cli_add.add,
            "language": lang_detect.language}


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return COMMANDS[args.cmd](paths.script_vault(), args)
    except ConfigError as e:
        print(L(f"配置错误：{e}", f"Config error: {e}"), file=sys.stderr)
        return EXIT_CONFIG
    except LockBusy as e:
        print(e, file=sys.stderr)
        return EXIT_BUSY
    except ReportError as e:
        print(L(f"抓取失败：{e}", f"Fetch failed: {e}"), file=sys.stderr)
        return EXIT_FAIL


if __name__ == "__main__":
    sys.exit(main())
