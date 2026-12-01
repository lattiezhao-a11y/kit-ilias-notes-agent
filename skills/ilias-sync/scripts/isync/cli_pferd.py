"""Subcommands that need the network: discover and login."""
import argparse
import datetime
import json
import os
import subprocess
import sys
from pathlib import Path

from .i18n import L
from . import config, edition, paths, pferd_report
from .config import Config, ConfigError
from .doctor import INSTALL
from .pferd_cfg import render, write_private
from .runlock import RunLock
from .runner import OUTPUT_DIRS, RunResult, run_pferd, tighten_permissions, timing

LOGIN_TIMEOUT_S = 600
EXIT_FAIL, EXIT_CONFIG = 1, 2


def run_id() -> str:
    return datetime.datetime.now().strftime("%Y-%m-%d_%H%M%S")


def open_session(vault: Path, semester: str | None) -> tuple[Config, Path, RunLock]:
    cfg = config.load(vault, semester)
    cfg_path, lock = lock_and_render(vault, cfg, [c for c in cfg.courses if c.enabled])
    return cfg, cfg_path, lock


def lock_and_render(vault: Path, cfg: Config, courses: list, full_recheck: bool = False,
                    fetch: bool = True) -> tuple[Path, RunLock]:
    """Do all checks and render in memory first; only then create directories, take the lock and write the config, so nothing happens before the lock. With fetch=False, only take the lock."""
    probs = paths.mirror_problems(vault, cfg.mirror)
    if (cfg.mirror.exists() or cfg.mirror.is_symlink()) and not cfg.mirror.is_dir():
        probs.append(L(f"镜像路径 {cfg.mirror} 不是目录", f"Mirror path {cfg.mirror} is not a directory"))
    if probs:
        raise ConfigError(L("；", "; ").join(probs))
    text = None
    if fetch:
        if not (cfg.pferd_bin.is_file() and os.access(cfg.pferd_bin, os.X_OK)):
            raise ConfigError(L(f"找不到可执行的 PFERD：{cfg.pferd_bin}。安装隔离环境：{INSTALL}", f"Cannot find an executable PFERD: {cfg.pferd_bin}. Install an isolated environment: {INSTALL}"))
        timing(cfg)
        text = render(cfg, courses, full_recheck)
    cfg.mirror.mkdir(mode=0o700, parents=True, exist_ok=True)
    lock = RunLock(cfg.mirror)
    cfg_path = cfg.mirror / "state" / "pferd.generated.cfg"
    try:
        if text is not None:
            write_private(cfg_path, text)
    except BaseException:
        lock.release()
        raise
    return cfg_path, lock


def stop(proc: subprocess.Popen, grace: float) -> None:
    """Interactive login shares the terminal group, so no killpg: only terminate the PFERD process itself."""
    proc.terminate()
    try:
        proc.wait(grace)
    except subprocess.TimeoutExpired:
        proc.kill()
        proc.wait()


def explain(r: RunResult) -> str:
    log = L(f"（日志：{r.log}）", f" (log: {r.log})") if r.log else ""
    return L(f"抓取失败 [{r.kind}]：{r.detail}{log}", f"Fetch failed [{r.kind}]: {r.detail}{log}")


def discover(vault: Path, args: argparse.Namespace) -> int:
    cfg, cfg_path, lock = open_session(vault, args.semester)
    with lock:
        r = run_pferd(cfg, "discover", cfg_path, run_id())
        if not r.ok:
            print(explain(r), file=sys.stderr)
            return EXIT_FAIL
        report = pferd_report.load_report(cfg.mirror / OUTPUT_DIRS["discover"] / ".report")
    titles = pferd_report.top_titles(report)
    warnings = pferd_report.dedup_warnings(titles)
    editions = {t: edition.edition_of_title(t) for t in titles}
    if args.json:
        print(json.dumps({"titles": titles, "editions": editions, "warnings": warnings}, ensure_ascii=False, indent=1))
        return 0
    print(L(f"Favoriten 中共 {len(titles)} 个条目：", f"Favoriten has {len(titles)} entries:"))
    for t in titles:
        print(f"- {t}" + (L(f"（学期标记 {editions[t]}）", f" (semester mark {editions[t]})") if editions[t] else ""))
    for w in warnings:
        print(f"⚠️ {w}")
    return 0


def login(vault: Path, args: argparse.Namespace) -> int:
    if not sys.stdin.isatty():
        print(L("login 需要在你自己的终端里运行（这里没有终端，无法安全地输入密码）", "login must be run in your own terminal (there is no terminal here, so the password cannot be entered safely)"), file=sys.stderr)
        return EXIT_CONFIG
    cfg, cfg_path, lock = open_session(vault, args.semester)
    with lock:
        print(L("PFERD 会在下面提示输入 KIT 密码，并把它存进系统 keyring。", "PFERD will prompt for your KIT password below and store it in the system keyring."))
        proc = subprocess.Popen([str(cfg.pferd_bin), "--config", str(cfg_path), "-C", "discover"],
                                umask=0o077, cwd=cfg.mirror, env={**os.environ, "PFERD_NO_UPDATE_CHECK": "1"})
        why = None
        try:
            code = proc.wait(LOGIN_TIMEOUT_S)
            why = None if code == 0 else L(f"PFERD 退出码 {code}", f"PFERD exit code {code}")
        except subprocess.TimeoutExpired:
            why = L(f"超过 {LOGIN_TIMEOUT_S} 秒未完成", f"Not finished after {LOGIN_TIMEOUT_S} seconds")
        except KeyboardInterrupt:
            why = L("已按 Ctrl-C 取消", "Cancelled with Ctrl-C")
        finally:
            try:
                if proc.poll() is None:
                    stop(proc, timing(cfg)["kill_grace_s"])
            finally:
                tighten_permissions(cfg.mirror)
        if why:
            print(L(f"登录没有完成（{why}）", f"Login did not finish ({why})"), file=sys.stderr)
            return EXIT_FAIL
        r = run_pferd(cfg, "discover", cfg_path, run_id())
    if not r.ok:
        print(explain(r), file=sys.stderr)
        return EXIT_FAIL
    print(L("登录成功，keyring 已保存密码；非交互检查通过。", "Login succeeded, the password is saved in the keyring; the non-interactive check passed."))
    return 0
