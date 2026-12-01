"""Run PFERD non-interactively: keyring pre-check, no terminal, output watching, overall time limit, tightened permissions."""
import os
import selectors
import signal
import subprocess
import time
from dataclasses import dataclass
from pathlib import Path

from .i18n import L
from .config import Config, ConfigError, setting_num
from .runlock import keyring_check, venv_python

OUTPUT_DIRS = {"kit": "pferd", "discover": "discover"}
TAIL = 64


@dataclass
class RunResult:
    kind: str
    detail: str
    exit_code: int | None
    log: Path | None

    @property
    def ok(self) -> bool:
        return self.kind == "ok"


def timing(cfg: Config) -> dict:
    s = cfg.settings
    if not isinstance(s.get("pferd"), dict):
        raise ConfigError(L("settings.toml：缺少 [pferd] 表", "settings.toml: missing [pferd] table"))
    pats = s["pferd"].get("prompt_patterns")
    if (not isinstance(pats, list) or not pats
            or not all(isinstance(p, str) and p.strip() for p in pats)):
        raise ConfigError(L(f"settings.toml：[pferd].prompt_patterns = {pats!r}，应为非空字符串组成的非空列表", f"settings.toml: [pferd].prompt_patterns = {pats!r}, expected a non-empty list of non-empty strings"))
    return {"timeout_min": setting_num(s, "pferd", "timeout_min", 1, 240),
            "discover_timeout_s": setting_num(s, "pferd", "discover_timeout_s", 10, 3600),
            "keyring_check_timeout_s": setting_num(s, "pferd", "keyring_check_timeout_s", 1, 300),
            "kill_grace_s": setting_num(s, "pferd", "kill_grace_s", 1, 60),
            "prompt_patterns": pats}


def tighten_permissions(mirror: Path) -> None:
    for d in [mirror, mirror / "state", *(mirror / n for n in OUTPUT_DIRS.values())]:
        if d.is_dir() and not d.is_symlink():
            os.chmod(d, 0o700)
    for n in OUTPUT_DIRS.values():
        if (mirror / n).is_symlink():
            continue
        for f in (".cookies", ".report"):
            p = mirror / n / f
            if p.is_file() and not p.is_symlink():
                os.chmod(p, 0o600)


def _signal_group(pgid: int, sig: int) -> bool:
    try:
        os.killpg(pgid, sig)
    except ProcessLookupError:
        return False
    return True


def kill_group(proc: subprocess.Popen, grace: float) -> None:
    _signal_group(proc.pid, signal.SIGTERM)
    end = time.monotonic() + grace
    while time.monotonic() < end and _signal_group(proc.pid, 0):
        proc.poll()
        time.sleep(0.05)
    if _signal_group(proc.pid, 0):
        _signal_group(proc.pid, signal.SIGKILL)
    proc.wait()


def _match(buf: bytes, patterns: list[str]) -> str | None:
    for p in patterns:
        if p.encode("utf-8") in buf:
            return "tfa_prompt" if p == "TFA" else "auth_prompt"
    return None


def _watch(proc: subprocess.Popen, log, deadline: float, patterns: list[str]) -> str | None:
    sel = selectors.DefaultSelector()
    sel.register(proc.stdout, selectors.EVENT_READ)
    tail = b""
    try:
        while True:
            left = deadline - time.monotonic()
            if left <= 0:
                return "timeout"
            if not sel.select(min(left, 0.5)):
                continue
            chunk = os.read(proc.stdout.fileno(), 4096)
            if not chunk:
                break
            log.write(chunk)
            log.flush()
            hit = _match(tail + chunk, patterns)
            if hit:
                return hit
            tail = (tail + chunk)[-TAIL:]
    finally:
        sel.close()
    try:
        proc.wait(max(deadline - time.monotonic(), 0))
    except subprocess.TimeoutExpired:
        return "timeout"
    return None


def run_pferd(cfg: Config, section: str, cfg_path: Path, run_id: str) -> RunResult:
    t = timing(cfg)
    timeout_s = t["timeout_min"] * 60 if section == "kit" else t["discover_timeout_s"]
    status, why = keyring_check(venv_python(cfg.pferd_bin), cfg.username, t["keyring_check_timeout_s"])
    if status != "present":
        kind = "auth_missing" if status == "absent" else "keyring_locked"
        return RunResult(kind, why or L("keyring 里没有该用户名的密码，请先在终端运行 login", "The keyring has no password for this username, run login in a terminal first"), None, None)
    cfg.mirror.mkdir(mode=0o700, parents=True, exist_ok=True)
    logs = cfg.mirror / "state" / "logs"
    logs.mkdir(mode=0o700, parents=True, exist_ok=True)
    log_path = logs / f"{run_id}.pferd.log"
    report = cfg.mirror / OUTPUT_DIRS[section] / ".report"
    started = time.time_ns()
    fd = os.open(log_path, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
    os.fchmod(fd, 0o600)
    with os.fdopen(fd, "wb") as log:
        proc = subprocess.Popen([str(cfg.pferd_bin), "--config", str(cfg_path), "-C", section],
                                stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                start_new_session=True, umask=0o077, cwd=cfg.mirror,
                                env={**os.environ, "PFERD_NO_UPDATE_CHECK": "1"})
        hit = "error"
        try:
            hit = _watch(proc, log, time.monotonic() + timeout_s, t["prompt_patterns"])
        finally:
            try:
                if hit is not None or proc.poll() is None:
                    kill_group(proc, t["kill_grace_s"])
            finally:
                try:
                    proc.stdout.close()
                finally:
                    tighten_permissions(cfg.mirror)
    if hit == "timeout":
        return RunResult("timeout", L(f"PFERD 超过 {timeout_s} 秒未结束，已终止", f"PFERD did not finish within {timeout_s} seconds and was terminated"), proc.returncode, log_path)
    if hit == "tfa_prompt":
        return RunResult(hit, L("ILIAS 要求 2FA，与「账号无 2FA」的设定不符；本工具不支持无人值守 2FA，请检查账号设置", "ILIAS asks for 2FA, which contradicts the \"account has no 2FA\" setting; this tool does not support unattended 2FA, check the account settings"),
                         proc.returncode, log_path)
    if hit:
        return RunResult(hit, L("PFERD 试图交互输入密码：keyring 中的密码可能已失效，请在终端运行 login 重新输入", "PFERD tried to ask for the password interactively: the password in the keyring may be invalid, run login in a terminal to enter it again"),
                         proc.returncode, log_path)
    if proc.returncode != 0:
        return RunResult("exit_nonzero", L(f"PFERD 退出码 {proc.returncode}", f"PFERD exit code {proc.returncode}"), proc.returncode, log_path)
    if not report.exists() or report.stat().st_mtime_ns <= started:
        return RunResult("report_stale", L(f"PFERD 没有在本次运行中更新 {report}", f"PFERD did not update {report} in this run"), 0, log_path)
    return RunResult("ok", "", 0, log_path)
