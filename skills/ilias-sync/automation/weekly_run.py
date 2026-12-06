#!/usr/bin/env python3
"""Weekly run for macOS and Windows (Linux uses the systemd timer): stage 1 sync, then stage 2 integration.

Usage:  python3 weekly_run.py <vault> [--agent claude|codex] [--force]

The scheduler starts this every Sunday at 03:00 and also at every login. It does nothing if this week's sync
already succeeded (since the last Sunday 03:00), so a Sunday missed because the computer was off is caught up at
the next login, and later logins in the same week cost nothing. Stage 2 runs only after a successful stage 1; a
failed stage 1 (e.g. a locked keyring) is retried at the next login. With --log (the schedulers pass it) all output is appended to
~/.local/state/ilias-sync/weekly.log.
"""
import argparse
import datetime
import hashlib
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
STATE = Path.home() / ".local" / "state" / "ilias-sync"
OK_CODES = (0, 3)   # 3 = some files had errors, the rest was imported


def last_due(now: datetime.datetime) -> datetime.datetime:
    """The most recent Sunday 03:00 at or before now (local time)."""
    sunday = (now - datetime.timedelta(days=(now.weekday() + 1) % 7)).replace(hour=3, minute=0, second=0, microsecond=0)
    return sunday if sunday <= now else sunday - datetime.timedelta(days=7)


def stamp_file(vault: Path) -> Path:
    return STATE / f"weekly_ok_{hashlib.sha1(str(vault).encode()).hexdigest()[:10]}"


def done_this_week(vault: Path, now: datetime.datetime) -> bool:
    f = stamp_file(vault)
    try:
        last = datetime.datetime.fromisoformat(f.read_text(encoding="utf-8").strip())
    except (OSError, ValueError):
        return False
    return last >= last_due(now)


def _logged(run, fh):
    def wrapped(cmd, **kw):
        return run(cmd, stdout=fh, stderr=subprocess.STDOUT, **kw)
    return wrapped


def main(argv=None, run=subprocess.run, now=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("vault")
    ap.add_argument("--agent", choices=["claude", "codex"])
    ap.add_argument("--force", action="store_true", help="run even if this week's sync already succeeded")
    ap.add_argument("--log", action="store_true", help="append all output to ~/.local/state/ilias-sync/weekly.log")
    a = ap.parse_args(argv)
    if a.log:
        STATE.mkdir(parents=True, exist_ok=True)
        fh = open(STATE / "weekly.log", "a", encoding="utf-8", buffering=1)
        sys.stdout = sys.stderr = fh
        run = _logged(run, fh)
    vault = Path(a.vault).resolve()
    now = now or datetime.datetime.now()
    STATE.mkdir(parents=True, exist_ok=True)
    if not a.force and done_this_week(vault, now):
        print(f"{now:%Y-%m-%d %H:%M} this week's sync already succeeded, nothing to do")
        return 0
    print(f"{now:%Y-%m-%d %H:%M} stage 1: sync", flush=True)
    code = run([sys.executable, str(HERE.parent / "scripts" / "ilias_sync.py"), "sync"], cwd=vault).returncode
    if code not in OK_CODES:
        print(f"stage 1 failed (exit {code}); retried at the next login or next Sunday", flush=True)
        return code
    stamp_file(vault).write_text(now.isoformat(timespec="seconds"))
    if not a.agent:
        return code
    print(f"{datetime.datetime.now():%Y-%m-%d %H:%M} stage 2: {a.agent}", flush=True)
    return run([sys.executable, str(HERE / "run_agent.py"), a.agent], cwd=vault).returncode


if __name__ == "__main__":
    sys.exit(main())
