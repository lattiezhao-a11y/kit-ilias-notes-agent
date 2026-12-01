"""Sync state MIRROR/state/state.json: source relations and delivered content."""
import datetime
import json
import os
from pathlib import Path

from .i18n import L
from .pferd_cfg import write_private

VIA = ("new", "updated", "identical")


def state_path(mirror: Path) -> Path:
    return mirror / "state" / "state.json"


def empty() -> dict:
    return {"schema": 1, "updated_at": None, "courses": {}}


def _str(v) -> bool:
    return isinstance(v, str) and v != ""


def _entry_ok(e, keys: tuple[str, ...]) -> bool:
    return isinstance(e, dict) and all(_str(e.get(k)) for k in keys)


def _keys_ok(d: dict) -> bool:
    return all(_str(k) for k in d)


def valid(data) -> bool:
    if not (isinstance(data, dict) and type(data.get("schema")) is int and data["schema"] == 1
            and "updated_at" in data and (data["updated_at"] is None or _str(data["updated_at"]))
            and isinstance(data.get("courses"), dict) and _keys_ok(data["courses"])):
        return False
    for c in data["courses"].values():
        if not (isinstance(c, dict) and _str(c.get("local_folder")) and isinstance(c.get("provenance"), dict)
                and isinstance(c.get("delivered"), dict) and _keys_ok(c["provenance"]) and _keys_ok(c["delivered"])):
            return False
        if not all(_entry_ok(e, ("sha256", "local_path", "via", "run_id")) and e["via"] in VIA
                   for e in c["provenance"].values()):
            return False
        if not all(_entry_ok(e, ("local_path", "run_id")) for e in c["delivered"].values()):
            return False
    return True


def load(mirror: Path) -> tuple[dict, str | None]:
    """Return (state, warning); a corrupt file is renamed to state.json.corrupt-<timestamp> and the run continues with an empty state."""
    p = state_path(mirror)
    if not p.exists():
        return empty(), None
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, UnicodeDecodeError):
        data = None
    if valid(data):
        return data, None
    bad = _keep_corrupt(p)
    return empty(), L(f"同步状态文件损坏，已改名为 {bad.name} 并以空状态继续（曾处理过的文件可能再次进入 _neu/）", f"The sync state file is corrupt; renamed to {bad.name} and continuing with an empty state (files handled before may enter _neu/ again)")


def _keep_corrupt(p: Path) -> Path:
    stem = f"state.json.corrupt-{datetime.datetime.now().strftime('%Y%m%d-%H%M%S-%f')}"
    n = 1
    while True:
        bad = p.with_name(stem if n == 1 else f"{stem}-{n}")
        try:
            os.link(p, bad)
        except FileExistsError:
            n += 1
            continue
        p.unlink()
        return bad


def course(state: dict, key: str, local_folder: str) -> dict:
    c = state["courses"].setdefault(key, {"local_folder": local_folder, "provenance": {}, "delivered": {}})
    c["local_folder"] = local_folder
    return c


def record_provenance(state: dict, key: str, local_folder: str, mirror_rel: str, sha: str,
                      local_path: str, via: str, run_id: str) -> None:
    if via not in VIA:
        raise ValueError(L(f"未知的 via：{via!r}", f"Unknown via: {via!r}"))
    course(state, key, local_folder)["provenance"][mirror_rel] = {
        "sha256": sha, "local_path": local_path, "via": via, "run_id": run_id}


def record_delivered(state: dict, key: str, local_folder: str, sha: str, local_path: str, run_id: str) -> None:
    course(state, key, local_folder)["delivered"][sha] = {"local_path": local_path, "run_id": run_id}


def save(mirror: Path, state: dict) -> None:
    state["updated_at"] = datetime.datetime.now().astimezone().isoformat(timespec="seconds")
    write_private(state_path(mirror), json.dumps(state, ensure_ascii=False, indent=1, sort_keys=True))
