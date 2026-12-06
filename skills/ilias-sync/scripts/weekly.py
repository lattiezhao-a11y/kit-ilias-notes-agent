#!/usr/bin/env python3
"""Check before phase two (consolidation) of the weekly automation: where this week's sync reports are, which courses to consolidate, and whether `_md` is fully converted.

Usage (run in the vault root, standard library only):
    python3 .claude/skills/ilias-sync/scripts/weekly.py ready [--max-age-days 3] [--wait-hours 6] [--poll-minutes 5]

What it does:
1. Collect the `*_apply.json` files in report_dir from the last --max-age-days days and merge them per course (the newest report wins for each course). If there is none, phase one (sync) did not run this week: exit 2.
2. For every `apply` course in the reports, count PDFs not yet converted with pdf_to_md.py --dry-run.
3. If some are not converted: wait while a conversion is running (pdf_to_md.py's lock in ~/.local/share/mineru/running/); if it is not running, start it once; wait at most --wait-hours.
4. Print one line per course: `READY|PENDING <course folder> new=... changed=... md_pending=...` (new/changed are the files waiting for consolidation in the manifest right now); one `CONFIRM <course folder> key=<key>` line per course held back by the bulk update guard (only these need the user to confirm a new edition); then the report paths used (one `REPORT ...` line each).

Exit codes: 0 all converted; 3 still unconverted PDFs at timeout (consolidate only READY courses, the rest next week); 2 no report this week or a config problem.
"""
import argparse
import datetime
import glob
import json
import os
import shutil
import subprocess
import sys
import time
import tomllib
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from isync import config, manifest_bridge, md_convert, portable  # noqa: E402
from isync.i18n import L  # noqa: E402

SKILL = Path(__file__).resolve().parents[1]
_VAULT_CFG = SKILL.parents[2] / ".claude" / "skills" / "ilias-sync" / "settings.toml"
# Configuration lives in <vault>/.claude/skills/ilias-sync, also when this runs from the .agents copy (Codex).
SETTINGS = _VAULT_CFG if _VAULT_CFG.exists() else SKILL / "settings.toml"


def recent_reports(vault: Path, report_dir: str, max_age_days: float) -> list[Path]:
    """Apply reports from the last max_age_days days, oldest first (a report for a single course counts too; they are merged per course)."""
    cutoff = datetime.datetime.now().timestamp() - max_age_days * 86400
    return [Path(f) for f in sorted(glob.glob(str(vault / report_dir / "*_apply.json")))
            if Path(f).stat().st_mtime >= cutoff]


def apply_courses(reports: list[dict], vault: Path) -> list[dict]:
    """Merge per course; the newest report wins for each course (notes_status is the running count of files waiting in the manifest, so the newest is enough)."""
    per: dict[str, dict] = {}
    for rep in reports:
        for c in rep.get("courses", []):
            if c.get("effective_mode") != "apply":
                continue
            ns = c.get("notes_status") or {}
            cur = per.setdefault(c["local_folder"], {"folder": c["local_folder"],
                                                      "root": vault / "Courses" / c["local_folder"]})
            cur["new"], cur["changed"] = ns.get("new", 0), ns.get("changed", 0)
    return [per[k] for k in sorted(per)]


def blocked(reports: list[dict]) -> list[tuple[str, str]]:
    """(folder, key) of courses whose newest report stopped at the bulk update guard: only these need the user's confirmation.
    A detected new edition without the guard is informational (the new term's files arrive week by week)."""
    last: dict[str, tuple[str, str | None]] = {}
    for rep in reports:
        for c in rep.get("courses", []):
            last[c["local_folder"]] = (c["key"], c.get("downgraded_reason"))
    return [(f, k) for f, (k, why) in sorted(last.items()) if why == "bulk_update_guard"]


def current_status(vault: Path) -> dict[str, tuple[int, int]]:
    """Current (new, changed) waiting for consolidation in each course manifest: the numbers in a report are from sync time, and consolidated courses are back to zero."""
    out = {}
    try:
        cfg = config.load(vault, require_local=False)
    except Exception as e:  # noqa: BLE001 - if unavailable, fall back to the numbers in the report
        print(L(f"WARN 读不了课程表（{e}），new/changed 用同步报告里的数", f"WARN cannot read the course table ({e}), using the new/changed numbers from the sync report"), file=sys.stderr)
        return out
    for c in cfg.courses:
        root = vault / "Courses" / c.local_folder
        st = manifest_bridge.notes_status(c, root)
        if st.get("state") == "ok":
            out[c.local_folder] = (st["new"], st["changed"])
    return out


def converter_running(run=subprocess.run) -> bool:
    """A pdf_to_md run holds a lock in ~/.local/share/mineru/running/ for its whole duration (any operating system);
    on Linux, systemd units ilias-pdf2md-* started by older versions count too."""
    d = Path(os.environ.get("PDF_TO_MD_RUNNING") or "~/.local/share/mineru/running").expanduser()
    if d.is_dir() and any(portable.is_locked(f) for f in d.glob("*.lock")):
        return True
    if not shutil.which("systemctl"):
        return False
    try:
        r = run(["systemctl", "--user", "list-units", "ilias-pdf2md-*", "--state=active", "--no-legend", "--plain"],
                capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=30)
    except (OSError, subprocess.TimeoutExpired):
        return False
    return bool(r.stdout.strip())


def ready(vault: Path, args, pending=md_convert.pending, start=md_convert.start, running=converter_running,
          sleep=time.sleep, now=time.monotonic, status=current_status, settings_path: Path = SETTINGS) -> int:
    settings = tomllib.loads(settings_path.read_text(encoding="utf-8"))
    paths = settings.get("paths", {})
    reps = recent_reports(vault, paths.get("report_dir", "ilias-sync/reports"), args.max_age_days)
    if not reps:
        print(L(f"最近 {args.max_age_days:g} 天没有 apply 同步报告：本周第一阶段（同步）没跑成，"
                f"看 {paths.get('report_dir', 'ilias-sync/reports')} 里最新的报告",
                f"No apply sync report in the last {args.max_age_days:g} days: phase one (sync) did not run this week, "
                f"check the newest report in {paths.get('report_dir', 'ilias-sync/reports')}"))
        return 2
    loaded = [json.loads(r.read_text(encoding="utf-8")) for r in reps]
    courses = apply_courses(loaded, vault)
    now_status = status(vault)
    for c in courses:
        c["new"], c["changed"] = now_status.get(c["folder"], (c["new"], c["changed"]))
    deadline, restarted = now() + args.wait_hours * 3600, False
    while True:
        for c in courses:
            c["md_pending"] = pending([c["root"]]) if c["root"].is_dir() else 0
        left = [c for c in courses if c["md_pending"]]
        if not left or now() >= deadline:
            break
        if not running():
            if restarted:  # started once and stopped again: what is left failed to convert, stop waiting
                break
            log = Path(paths.get("mirror_dir", str(vault))) / "logs" / f"weekly_{datetime.date.today()}_pdf_to_md.log"
            print(start([c["root"] for c in left], log,
                        archive=vault / paths.get("archive_dir", "ilias-sync/archive")), flush=True)
            restarted = True
        sleep(args.poll_minutes * 60)
    for c in courses:
        state = "PENDING" if c["md_pending"] else "READY"
        print(f"{state} {c['folder']} new={c['new']} changed={c['changed']} md_pending={c['md_pending']}")
    for folder, key in blocked(loaded):
        print(f"CONFIRM {folder} key={key}")
    for r in reps:
        print(f"REPORT {r.relative_to(vault).as_posix()}")
    return 3 if left else 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=L("每周自动化第二阶段（整合）开始前的检查：本周同步报告在哪、哪些课要整合、`_md` 是否已全部转完。", __doc__.splitlines()[0]))
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("ready", help=L("检查本周报告与 _md 转换是否完成，必要时等待", "Check that this week's reports exist and the _md conversion is done, waiting if needed"))
    r.add_argument("--vault", default=".")
    r.add_argument("--max-age-days", type=float, default=3)
    r.add_argument("--wait-hours", type=float, default=6)
    r.add_argument("--poll-minutes", type=float, default=5)
    a = ap.parse_args(argv)
    return ready(Path(a.vault).resolve(), a)


if __name__ == "__main__":
    sys.exit(main())
