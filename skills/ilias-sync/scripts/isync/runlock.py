"""Run lock (flock) and keyring pre-check (step 1 of the non-interactive run)."""
import os
import subprocess
from pathlib import Path
from . import portable
from .i18n import L

CHECK = ("import sys, keyring; "
         "sys.stdout.write('present' if keyring.get_password('PFERD', sys.argv[1]) else 'absent')")


class LockBusy(Exception):
    """Another login/discover/sync is running: the caller exits with code 4."""


class RunLock:
    def __init__(self, mirror: Path):
        state = mirror / "state"
        state.mkdir(mode=0o700, parents=True, exist_ok=True)
        self.path = state / "lock"
        self.fd = os.open(self.path, os.O_RDWR | os.O_CREAT, 0o600)
        self.fh = os.fdopen(self.fd, "r+b", buffering=0, closefd=False)
        try:
            if not portable.lock(self.fh, blocking=False):
                raise BlockingIOError
        except BlockingIOError:
            self.release()
            raise LockBusy(L(f"已有 login/discover/sync 在运行（锁 {self.path}）", f"A login/discover/sync is already running (lock {self.path})")) from None
        except BaseException:
            self.release()
            raise

    def release(self) -> None:
        fd, self.fd = self.fd, -1
        if fd >= 0:
            getattr(self, "fh", None) and self.fh.close()
            os.close(fd)

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.release()


def venv_python(pferd_bin: Path) -> Path:
    return pferd_bin.parent / portable.exe("python")


def keyring_check(python: Path, username: str, timeout_s: float) -> tuple[str, str]:
    """Return (present|absent|locked, message); the password stays in the check process memory, only whether it exists is returned."""
    try:
        proc = subprocess.Popen([str(python), "-I", "-c", CHECK, username], stdin=subprocess.DEVNULL,
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8", errors="replace",
                                **portable.new_group())
    except OSError as e:
        return "locked", L(f"无法运行 keyring 检查（{python}）：{e}", f"Cannot run the keyring check ({python}): {e}")
    try:
        out, err = proc.communicate(timeout=timeout_s)
    except subprocess.TimeoutExpired:
        portable.kill_group(proc)
        proc.communicate()
        return "locked", L(f"keyring 检查 {timeout_s} 秒内没有返回（密钥环可能已锁定）", f"The keyring check did not return within {timeout_s} seconds (the keyring may be locked)")
    if proc.returncode == 0 and out in ("present", "absent"):
        return out, ""
    return "locked", L(f"keyring 检查失败（退出码 {proc.returncode}）：{err.strip()[-300:] or '非预期输出'}", f"Keyring check failed (exit code {proc.returncode}): {err.strip()[-300:] or 'unexpected output'}")
