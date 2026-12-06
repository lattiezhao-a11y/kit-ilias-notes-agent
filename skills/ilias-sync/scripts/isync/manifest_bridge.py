"""Call course-consolidate's source_manifest.py as a subprocess: notes status and the baseline before the first apply."""
import json
import subprocess
import sys
from pathlib import Path

from .i18n import L
from .config import Course

SCRIPT = Path(__file__).resolve().parents[3] / "course-consolidate" / "scripts" / "source_manifest.py"


def _args(course: Course, root: Path) -> list[str]:
    out = [str(root)]
    if course.complete_md:
        out += ["--complete", course.complete_md]
    if course.dirs:
        out += ["--dirs", json.dumps(course.dirs, ensure_ascii=False)]
    return out


def _run(cmd: str, course: Course, root: Path, *extra: str) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, str(SCRIPT), cmd, *_args(course, root), *extra], stdin=subprocess.DEVNULL,
                          capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=300)


def notes_status(course: Course, root: Path) -> dict:
    """Return notes_status; if the script is missing or fails, state = "error" and the report says it cannot be determined."""
    empty = {"manifest": None, "complete_md": None, "baseline": None, "new": 0, "changed": 0, "removed": 0,
             "renamed": 0, "neu_pending": 0}
    if not root.is_dir():
        return {**empty, "state": "no_folder"}
    try:
        r = _run("status", course, root, "--json")
    except (OSError, subprocess.TimeoutExpired) as e:
        return {**empty, "state": "error", "error": str(e)}
    if r.returncode != 0:
        return {**empty, "state": "error", "error": (r.stderr or r.stdout).strip()[-300:]}
    try:
        data = json.loads(r.stdout)
    except json.JSONDecodeError as e:
        return {**empty, "state": "error", "error": L(f"source_manifest.py 输出不是 JSON：{e}", f"source_manifest.py output is not JSON: {e}")}
    if data["state"] != "ok":
        return {**empty, "state": data["state"], "complete_md": data["complete_md"]}
    return {**empty, "state": "ok", "manifest": data["manifest"], "complete_md": data["complete_md"],
            "baseline": data["baseline"], "new": len(data["new"]), "changed": len(data["changed"]),
            "removed": len(data["removed"]), "renamed": len(data["renamed"]), "neu_pending": data["neu_pending"]}


def init_baseline(course: Course, root: Path) -> str | None:
    """When _complete.md exists but no manifest, create the bootstrap baseline; return None on success or when nothing is needed, otherwise an error message."""
    st = notes_status(course, root)
    if st["state"] != "no_manifest":
        return st.get("error") if st["state"] == "error" else None
    try:
        r = _run("init", course, root)
    except (OSError, subprocess.TimeoutExpired) as e:
        return str(e)
    return None if r.returncode == 0 else (r.stderr or r.stdout).strip()[-300:]
