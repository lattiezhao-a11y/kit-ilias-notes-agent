"""Main sync flow: fetch, snapshot, per-course compare and plan, apply (courses in apply mode), report."""
import argparse
import datetime
import json
import os
import sys
import time
from pathlib import Path

from .i18n import L
from . import config, edition, layout, manifest_bridge, md_convert, neu_sort, plan, pferd_report, scan, state
from .apply_run import apply_course
from .included import drop_contained_tasks
from .classify import classify, classify_rules, source_of
from .cli_pferd import explain, lock_and_render, run_id
from .config import Config, ConfigError, _rel_ok, setting
from .match_late import match
from .report_json import report_json, write_text
from .report_md import render
from .runner import OUTPUT_DIRS, run_pferd

EXIT_FETCH, EXIT_FILE_ERRORS = 1, 3


def _now() -> str:
    return datetime.datetime.now().astimezone().isoformat(timespec="seconds")


def report_dir(cfg: Config) -> Path:
    rel = setting(cfg.settings, "paths", "report_dir", str)
    if not _rel_ok(rel):
        raise ConfigError(L(f"settings.toml：[paths].report_dir = {rel!r} 必须是 vault 内的相对路径", f"settings.toml: [paths].report_dir = {rel!r} must be a relative path inside the vault"))
    return cfg.vault / rel


def retry_delay(cfg: Config) -> int:
    """Seconds to wait before retrying after a failed fetch: environment variable ISYNC_RETRY_DELAY_S first, then [pferd].retry_delay_s, default 600."""
    env = os.environ.get("ISYNC_RETRY_DELAY_S")
    if env is not None:
        return max(int(env), 0)
    return int(cfg.settings.get("pferd", {}).get("retry_delay_s", 600))


def fetch(cfg: Config, courses: list, cfg_path: Path, rid: str, args) -> tuple[dict, set[str] | None]:
    """Run PFERD and write each course snapshot; return (fetch fields, top-level Favoriten titles of this run or None)."""
    info = {"ran": True, "ok": False, "exit_code": None, "pferd_version": cfg.settings["pferd"]["version"],
            "warnings": 0, "errors": 0, "full_recheck": args.full_recheck,
            "redownload": "always" if args.full_recheck else cfg.settings["pferd"]["redownload"],
            "failure_kind": None, "detail": None}
    r = run_pferd(cfg, "kit", cfg_path, rid)
    retried = False
    if r.kind == "exit_nonzero":
        # ILIAS sometimes sends a single folder back to the home page (seen once on a tutorial folder, self-healed after a few minutes),
        # and PFERD then exits 1 for the whole run without writing a report. The unattended weekly sync waits and retries once, so one transient error does not cost a whole week.
        delay = retry_delay(cfg)
        print(L(f"抓取失败（{explain(r)}），{delay // 60} 分钟后重试一次", f"Fetch failed ({explain(r)}), retrying once in {delay // 60} minutes"), flush=True)
        time.sleep(delay)
        r, retried = run_pferd(cfg, "kit", cfg_path, rid + "_retry"), True
    info["exit_code"] = r.exit_code
    if not r.ok:
        info.update(failure_kind=r.kind, detail=explain(r) + (L("（已重试一次，仍失败）", " (retried once, still failed)") if retried else ""))
        return info, None
    rep = pferd_report.load_report(cfg.mirror / OUTPUT_DIRS["kit"] / ".report")
    info.update(ok=True, warnings=len(rep["encountered_warnings"]), errors=len(rep["encountered_errors"]))
    pferd_report.write_snapshots(cfg.mirror, cfg.semester, courses, rep, rid, _now())
    return info, set(pferd_report.top_titles(rep))


def course_plan(cfg: Config, c, st: dict, fetch_ok: bool, titles: set[str] | None, rules: dict, cache,
                args) -> tuple[plan.CoursePlan, dict]:
    root = cfg.vault / "Courses" / c.local_folder
    snap = pferd_report.load_snapshot(cfg.mirror, cfg.semester, c.key)
    found = titles if titles is not None else set(snap["found_titles"]) if snap else set()
    missing = pferd_report.missing_sources(c, found) if snap else []
    lay = layout.resolve(root, cfg.settings, c)
    cp = plan.CoursePlan(c, lay, snapshot=snap, missing_sources=missing)
    if snap is None:
        cp.warnings.append(L("该课还没有远端清单快照：先不带 --no-fetch 运行一次", "This course has no remote listing snapshot yet: run once without --no-fetch"))
    else:
        ms, gone = scan.scan_mirror(cfg.mirror / OUTPUT_DIRS["kit"], cfg.semester, c, set(snap["files"]))
        ls = scan.scan_local(lay, layout.derived_re(cfg.settings))
        arch = scan.scan_archive(cfg.vault / setting(cfg.settings, "paths", "archive_dir", str) / c.local_folder)

        def mcat(m):
            return classify(m, source_of(c, m), rules)[0]
        items = match(ms, ls, arch, st["courses"].get(c.key, {}), c, cfg.settings, mcat,
                      f"Courses/{c.local_folder}", args.reimport_dismissed)
        cp.entries = plan.build_entries(items, c, lay, rules)
        drop_contained_tasks(cp.entries, cfg.mirror / OUTPUT_DIRS["kit"])
        cp.remote_gone = plan.remote_gone(gone, snap)
        if cache is not None:
            loc = [(lf.sha256, root / lf.rel_path) for lf in ls if lf.category == "Vorlesung" and lf.ext == ".pdf"]
            rem = [(e.item.m.sha256, cfg.mirror / OUTPUT_DIRS["kit"] / e.item.m.mirror_path) for e in cp.entries
                   if e.category == "Vorlesung" and e.item.m.ext == ".pdf"]
            cp.edition = edition.course_edition(loc, rem, [s.title for s in c.sources], cache)
    bulk = plan.bulk_triggered([e.item for e in cp.entries], plan.guard_settings(cfg.settings))
    cp.effective_mode, cp.downgraded_reason = plan.effective_mode(
        c, cli_dry_run=args.dry_run, fetch_ok=fetch_ok, has_snapshot=snap is not None, missing=missing,
        folder_exists=root.is_dir(), ambiguous=bool(lay.ambiguous), bulk=bulk,
        confirmed=c.key in (args.confirm_bulk_update or []))
    return cp, root


def sync(vault: Path, args: argparse.Namespace) -> int:
    vault = Path(args.vault) if args.vault else vault
    cfg = config.load(vault, args.semester)
    if args.mirror:
        cfg.mirror = Path(args.mirror)
    courses = config.select(cfg, args.keys)
    rules = classify_rules(cfg.settings)
    out_dir = report_dir(cfg)
    rid, started = run_id(), _now()
    cfg_path, lock = lock_and_render(vault, cfg, courses, args.full_recheck, fetch=not args.no_fetch)
    with lock:
        if args.no_fetch:
            info, titles = {"ran": False, "ok": True, "failure_kind": None, "full_recheck": False}, None
        else:
            info, titles = fetch(cfg, courses, cfg_path, rid, args)
        st, warn = state.load(cfg.mirror)
        cache = edition.Cache(cfg.mirror) if edition.enabled(cfg.settings) else None
        results = [course_plan(cfg, c, st, info["ok"], titles, rules, cache, args) for c in courses]
        if cache is not None:
            cache.save()
        errors = sum(execute(cfg, cp, root, st, rid) for cp, root in results)
    plans = [p for p, _ in results]
    notes = {p.course.key: manifest_bridge.notes_status(p.course, root) for p, root in results}
    applied = any(p.effective_mode == "apply" for p in plans)
    mode = "failed" if info["ran"] and not info["ok"] else "apply" if applied else "dry-run"
    run = {"run_id": rid, "mode": mode, "semester": cfg.semester, "started_at": started, "finished_at": _now(),
           "fetch": info, "warnings": [warn] if warn else []}
    md_path = out_dir / f"{rid}_{mode}.md"
    rep = report_json(run, plans, notes, args.verbose_json)
    write_text(out_dir / f"{rid}_{mode}.json", json.dumps(rep, ensure_ascii=False, indent=1))
    body = render(run, plans, notes, vault, config.link_style(cfg.settings),
                  out_dir.relative_to(vault).as_posix() if out_dir.is_relative_to(vault) else "")
    moves = []
    if mode == "apply" and not os.environ.get("ISYNC_NO_NEU_SORT"):
        moves = neu_sort.sort_neu(vault, rep, setting(cfg.settings, "paths", "archive_dir", str),
                                  setting(cfg.settings, "classify", "review_regex", str))
        body += neu_sort.render(moves)
    write_text(md_path, body)
    for p in plans:
        print(L(f"{p.course.key}：{p.effective_mode}" + (f"（{p.downgraded_reason}）" if p.downgraded_reason else ""), f"{p.course.key}: {p.effective_mode}" + (f" ({p.downgraded_reason})" if p.downgraded_reason else "")))
    if mode == "failed":
        print(info["detail"], file=sys.stderr)
    if moves:
        print(L(f"_neu 自动归类：移动 {sum(1 for m in moves if m['to'])} 份，留下 {sum(1 for m in moves if not m['to'])} 份", f"_neu auto-sort: moved {sum(1 for m in moves if m['to'])}, left {sum(1 for m in moves if not m['to'])}"))
    print(f"REPORT {md_path.relative_to(vault).as_posix()}")
    applied_roots = [root for p, root in results if p.effective_mode == "apply"]
    if applied_roots and not os.environ.get("ISYNC_NO_MD_CONVERT"):
        print(md_convert.start(applied_roots, cfg.mirror / "logs" / f"{rid}_pdf_to_md.log",
                               archive=cfg.vault / setting(cfg.settings, "paths", "archive_dir", str)))
    return EXIT_FETCH if mode == "failed" else EXIT_FILE_ERRORS if errors else 0


def execute(cfg: Config, cp: plan.CoursePlan, root: Path, st: dict, rid: str) -> int:
    """Before the first apply create the manifest baseline; on failure the course is downgraded; then run the plan. Returns the number of failed entries."""
    if cp.effective_mode != "apply":
        return 0
    err = manifest_bridge.init_baseline(cp.course, root)
    if err:
        cp.effective_mode = "dry-run"
        cp.warnings.append(L(f"建立 source manifest 基线失败，本课本轮只出报告：{err}", f"Creating the source manifest baseline failed, this course gets only a report this run: {err}"))
        return 0
    archive = setting(cfg.settings, "paths", "archive_dir", str)
    if not _rel_ok(archive):
        raise ConfigError(L(f"settings.toml：[paths].archive_dir = {archive!r} 必须是 vault 内的相对路径", f"settings.toml: [paths].archive_dir = {archive!r} must be a relative path inside the vault"))
    return apply_course(cfg.vault, cfg.mirror, cp, st, rid, archive, layout.derived_re(cfg.settings))
