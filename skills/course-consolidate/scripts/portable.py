"""Small helpers that differ between Linux, macOS and Windows (standard library only).

The same file is kept in ilias-sync/scripts/isync/portable.py and course-consolidate/scripts/portable.py (the two
skills don't import each other); a test checks that both copies are identical.
"""
import glob
import os
import shutil
import signal
import subprocess
import sys
import time
from pathlib import Path

WINDOWS = os.name == "nt"
VENV = Path.home() / ".local" / "share" / "ilias-sync" / "venv"


def venv_bin(venv: Path = VENV) -> Path:
    return venv / ("Scripts" if WINDOWS else "bin")


def exe(name: str) -> str:
    return name + ".exe" if WINDOWS else name


# ---- file locks -------------------------------------------------------------------------------------------

def lock(fh, blocking: bool = True) -> bool:
    """Exclusive lock on an open file; with blocking=False return False instead of waiting."""
    if WINDOWS:
        import msvcrt
        while True:
            try:
                fh.seek(0)
                msvcrt.locking(fh.fileno(), msvcrt.LK_NBLCK, 1)
                return True
            except OSError:
                if not blocking:
                    return False
                time.sleep(0.5)
    import fcntl
    try:
        fcntl.flock(fh.fileno(), fcntl.LOCK_EX | (0 if blocking else fcntl.LOCK_NB))
        return True
    except BlockingIOError:
        return False


def unlock(fh) -> None:
    if WINDOWS:
        import msvcrt
        fh.seek(0)
        try:
            msvcrt.locking(fh.fileno(), msvcrt.LK_UNLCK, 1)
        except OSError:
            pass
        return
    import fcntl
    fcntl.flock(fh.fileno(), fcntl.LOCK_UN)


def is_locked(path: Path) -> bool:
    """True while another process holds the lock on path."""
    if not path.exists():
        return False
    try:
        with open(path, "a+") as fh:
            if lock(fh, blocking=False):
                unlock(fh)
                return False
            return True
    except OSError:
        return False


# ---- processes --------------------------------------------------------------------------------------------

def new_group() -> dict:
    """Popen keyword arguments that start the child in its own process group (so it can be stopped as a whole)."""
    if WINDOWS:
        return {"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP}
    return {"start_new_session": True}


def detached() -> dict:
    """Popen keyword arguments for a background process that outlives its parent."""
    if WINDOWS:
        return {"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.DETACHED_PROCESS}
    return {"start_new_session": True}


def kill_group(proc: subprocess.Popen, hard: bool = True) -> None:
    """Stop a child started with new_group() together with its own children."""
    if WINDOWS:
        subprocess.run(["taskkill", "/T", *(["/F"] if hard else []), "/PID", str(proc.pid)],
                       capture_output=True, check=False)
        return
    try:
        os.killpg(proc.pid, signal.SIGKILL if hard else signal.SIGTERM)
    except (ProcessLookupError, PermissionError):
        pass


# ---- PDF text ---------------------------------------------------------------------------------------------

def _pypdf():
    """The pypdf module: from the current interpreter, else from the ilias-sync environment (pypdf is pure Python)."""
    try:
        import pypdf
        return pypdf
    except ImportError:
        pass
    for sp in glob.glob(str(VENV / "lib" / "python*" / "site-packages")) + [str(VENV / "Lib" / "site-packages")]:
        if Path(sp, "pypdf").is_dir() and sp not in sys.path:
            sys.path.append(sp)
            try:
                import pypdf
                return pypdf
            except ImportError:
                sys.path.remove(sp)
    return None


def pdf_backend() -> str | None:
    """"pdftotext", "pypdf" or None: what pdf_pages can use on this machine."""
    if shutil.which("pdftotext"):
        return "pdftotext"
    return "pypdf" if _pypdf() else None


def pdf_pages(path: Path, first: int = 1, last: int | None = None, layout: bool = False,
              timeout: float = 120) -> list[str] | None:
    """Text of pages first..last (1-based, inclusive), one string per page; None if no text could be extracted
    (no backend, scanned, encrypted or broken). Uses pdftotext when installed, otherwise pypdf."""
    tool = shutil.which("pdftotext")
    if tool:
        args = [tool, "-q", "-enc", "UTF-8", "-f", str(first)] + (["-l", str(last)] if last else [])
        args += (["-layout"] if layout else []) + [str(path), "-"]
        try:
            r = subprocess.run(args, capture_output=True, text=True, encoding="utf-8", errors="replace",
                               timeout=timeout, stdin=subprocess.DEVNULL)
        except (OSError, subprocess.TimeoutExpired):
            return None
        if r.returncode != 0:
            return None
        pages = r.stdout.split("\f")
        if pages and not pages[-1].strip():
            pages.pop()
        return pages
    mod = _pypdf()
    if mod is None:
        return None
    try:
        reader = mod.PdfReader(str(path))
        sel = reader.pages[first - 1:last]
        return [(p.extract_text() or "") for p in sel]
    except Exception:  # noqa: BLE001 - any parser error means "no text"
        return None


def pdf_page_count(path: Path) -> int | None:
    tool = shutil.which("pdfinfo")
    if tool:
        try:
            out = subprocess.run([tool, str(path)], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=60).stdout
            for line in out.splitlines():
                if line.startswith("Pages:"):
                    return int(line.split()[1])
        except (OSError, subprocess.SubprocessError, ValueError, IndexError):
            pass
    mod = _pypdf()
    if mod is None:
        return None
    try:
        return len(mod.PdfReader(str(path)).pages)
    except Exception:  # noqa: BLE001
        return None
