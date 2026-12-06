"""After a sync, convert course PDFs to Markdown in the background, without waiting for it to finish.

Only launches pdf_to_md.py from course-consolidate and never imports it (the consolidate scripts and isync do not import each other).
pdf_to_md.py converts only missing or outdated `_md` files and uses a file lock so only one conversion runs at a time.
"""
import re
import shutil
import subprocess
import sys
from pathlib import Path

from . import portable
from .i18n import L

SCRIPT = Path(__file__).resolve().parents[3] / "course-consolidate" / "scripts" / "pdf_to_md.py"
COUNT_RE = re.compile(r"would convert (\d+)")
# The MinerU service needs 6-9 GB of memory. If it stays in the caller's cgroup (e.g. an agent session),
# systemd-oomd can kill the whole session when memory is tight. So it is started with systemd-run as a separate
# user service, throttled with MemoryHigh: under memory pressure at worst the conversion is lost (it can be
# rerun), not other programs.
MEMORY_HIGH = "7G"


def wrap_systemd(cmd: list[str], log: Path, which=shutil.which) -> list[str] | None:
    """Return the command wrapped for systemd-run (own service, memory limit, output appended to the log), or None if systemd-run is missing."""
    sr = which("systemd-run")
    if not sr:
        return None
    unit = "ilias-pdf2md-" + re.sub(r"[^A-Za-z0-9_-]", "_", log.stem)
    return [sr, "--user", "--collect", "--quiet", f"--unit={unit}",
            "-p", f"MemoryHigh={MEMORY_HIGH}",
            "-p", f"StandardOutput=append:{log}", "-p", f"StandardError=append:{log}",
            f"--working-directory={Path.home()}", "--", *cmd]


def pending(roots: list[Path], script: Path = SCRIPT, run=subprocess.run) -> int:
    """Count PDFs still to convert via --dry-run (does not call MinerU, fast)."""
    r = run([sys.executable, "-I", str(script), *map(str, roots), "--dry-run"],
            capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=300)
    if r.returncode != 0:
        raise RuntimeError((r.stderr or r.stdout).strip()[-300:] or f"exit {r.returncode}")
    return sum(int(n) for n in COUNT_RE.findall(r.stdout))


def start(roots: list[Path], log: Path, script: Path = SCRIPT, run=subprocess.run,
          popen=subprocess.Popen, which=shutil.which, archive: Path | None = None) -> str:
    """archive: before re-converting an updated PDF, the old md and images are archived to <archive>/<course folder>/... (passed to pdf_to_md --archive-dir).

    Start the background conversion and return a one-line message for the user; on error only the message is returned and the sync result is unaffected.
    """
    roots = [r for r in roots if r.is_dir()]
    if not roots:
        return L("PDF→Markdown：没有需要处理的课程目录", "PDF→Markdown: no course folders to process")
    if not script.exists():
        return L(f"PDF→Markdown：找不到 {script}，未启动", f"PDF→Markdown: {script} not found, not started")
    try:
        n = pending(roots, script, run)
    except Exception as e:  # noqa: BLE001 - conversion is a side step; its failure must not make the sync fail
        return L(f"PDF→Markdown：预检失败（{e}），未启动", f"PDF→Markdown: pre-check failed ({e}), not started")
    if n == 0:
        return L("PDF→Markdown：全部已是最新，无需转换", "PDF→Markdown: everything is up to date, nothing to convert")
    log.parent.mkdir(parents=True, exist_ok=True)
    cmd = [sys.executable, "-I", "-u", str(script), *map(str, roots)]
    if archive:
        cmd += ["--archive-dir", str(archive)]
    wrapped = wrap_systemd(cmd, log, which)
    with open(log, "ab") as fh:
        if wrapped:
            popen(wrapped, stdout=fh, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, cwd=Path.home())
        else:
            popen(cmd, stdout=fh, stderr=subprocess.STDOUT,
                  stdin=subprocess.DEVNULL, cwd=Path.home(), **portable.detached())
    where = L("独立后台服务", "a separate background service") if wrapped else L("后台", "the background")
    return L(f"PDF→Markdown：{where}转换 {n} 份 PDF 已开始（不用等），日志 {log}",
             f"PDF→Markdown: converting {n} PDF(s) in {where} has started (no need to wait), log {log}")
