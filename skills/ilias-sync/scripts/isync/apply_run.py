"""Run the plan for one course with effective_mode = apply and save sync state after each entry."""
import datetime
from pathlib import Path

from .i18n import L
from . import state as st
from .apply import Refused, allowed_dirs, assert_inside, backup_path, cleanup_tmp, copy_verified, stale_txt
from .plan import COPY_STATUSES, CoursePlan, Entry
from .scan import sha256_of


def _copy_new(e: Entry, src: Path, root: Path, allowed: list[Path]) -> str:
    dst = root / e.dest
    assert_inside(dst, allowed)
    if dst.exists():
        raise Refused(L(f"目标已存在，拒绝覆盖：{dst}", f"Target already exists, refusing to overwrite: {dst}"))
    dst.parent.mkdir(parents=True, exist_ok=True)
    return copy_verified(src, dst)


def _update(e: Entry, src: Path, vault: Path, root: Path, allowed: list[Path], cp: CoursePlan, archive_course: Path,
            derived, now: datetime.datetime) -> None:
    t = e.item.target
    local = root / t.rel_path
    if local.is_symlink() or local.suffix.lower() != ".pdf" or not local.resolve().is_relative_to(root.resolve()):
        raise Refused(L(f"更新目标不是课程目录内的普通 PDF：{local}", f"Update target is not a regular PDF inside the course folder: {local}"))
    if sha256_of(local) != t.sha256:
        raise OSError(L("本地文件在比对后发生变化，未覆盖", "Local file changed after comparison, not overwritten"))
    backup = backup_path(archive_course, t.category, local, t.sha256, now)
    assert_inside(backup, allowed)
    if not backup.exists():
        backup.parent.mkdir(parents=True, exist_ok=True)
        if copy_verified(local, backup) != t.sha256:
            raise OSError(L(f"备份校验失败，未覆盖：{backup}", f"Backup verification failed, not overwritten: {backup}"))
    e.backup = backup.relative_to(vault).as_posix()
    copy_verified(src, local)
    remove, kept = stale_txt(root, cp.layout, t.rel_path, t.category, derived)
    for c in remove:
        if c.suffix != ".txt" or c.parent.name != "_txt" or c.is_symlink():
            raise Refused(L(f"拒绝删除：{c}", f"Refusing to delete: {c}"))
        c.unlink()
    e.txt_removed = [c.relative_to(vault).as_posix() for c in remove]
    e.txt_kept = [c.relative_to(vault).as_posix() for c in kept]


def apply_course(vault: Path, mirror: Path, cp: CoursePlan, state: dict, run_id: str, archive_dir: str,
                 derived) -> int:
    """Return the number of failed entries; state is saved after each successful file."""
    key, folder = cp.course.key, cp.course.local_folder
    root, pferd = vault / "Courses" / folder, mirror / "pferd"
    allowed = allowed_dirs(vault, cp, archive_dir)
    cleanup_tmp(allowed)
    now = datetime.datetime.now()
    local_of: dict[str, str] = {}
    errors = 0
    for e in sorted(cp.entries, key=lambda x: x.item.m.mirror_path):
        m, status = e.item.m, e.status
        try:
            if status in COPY_STATUSES and e.dest:
                sha = _copy_new(e, pferd / m.mirror_path, root, allowed)
                via = "new"
            elif status == "updated":
                _update(e, pferd / m.mirror_path, vault, root, allowed, cp, vault / archive_dir / folder, derived, now)
                sha, via = m.sha256, "updated"
            else:
                continue
        except (OSError, Refused) as ex:
            e.status, e.error = "error", str(ex)
            errors += 1
            continue
        e.applied = True
        path = f"Courses/{folder}/{e.dest}"
        local_of[m.mirror_path] = path
        st.record_delivered(state, key, folder, sha, path, run_id)
        st.record_provenance(state, key, folder, m.mirror_path, sha, path, via, run_id)
        st.save(mirror, state)
    for e in cp.entries:
        if e.item.status == "identical":
            path = f"Courses/{folder}/{e.item.target.rel_path}"
            local_of[e.item.m.mirror_path] = path
            st.record_provenance(state, key, folder, e.item.m.mirror_path, e.item.m.sha256, path, "identical", run_id)
    for e in cp.entries:
        if e.item.status == "duplicate" and e.item.of in local_of:
            st.record_provenance(state, key, folder, e.item.m.mirror_path, e.item.m.sha256, local_of[e.item.of],
                                 "identical", run_id)
    st.save(mirror, state)
    return errors
