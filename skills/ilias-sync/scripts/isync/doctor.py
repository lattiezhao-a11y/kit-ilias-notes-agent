"""doctor: self-check of environment and config. Each item gives a result and a fix hint; any failure exits with code 2."""
import argparse
import re
import stat
import subprocess
import sys
from pathlib import Path

from . import config, layout, paths
from .config import ConfigError
from . import portable
from .i18n import L
from .runlock import keyring_check, venv_python
from .runner import OUTPUT_DIRS, timing

SKILL_CODE = Path(__file__).resolve().parents[2]
MANIFEST_SCRIPT = SKILL_CODE.parent / "course-consolidate" / "scripts" / "source_manifest.py"
BACKEND = "import keyring; b = keyring.get_keyring(); print(type(b).__module__ + '.' + type(b).__name__)"
PYPDF = "import pypdf; print(pypdf.__version__)"
_VENV_TXT = "%USERPROFILE%\\.local\\share\\ilias-sync\\venv" if portable.WINDOWS else "~/.local/share/ilias-sync/venv"
_PIP = _VENV_TXT + ("\\Scripts\\pip" if portable.WINDOWS else "/bin/pip")
INSTALL = f"{'py' if portable.WINDOWS else 'python3'} -m venv {_VENV_TXT} && {_PIP} install -r " \
          f"{SKILL_CODE / 'requirements.lock'}"


class Report:
    def __init__(self):
        self.failed = 0

    def add(self, ok: bool, item: str, detail: str = "", fix: str = "", warn_only: bool = False) -> bool:
        mark = "✅" if ok else ("⚠️" if warn_only else "❌")
        line = f"{mark} {item}" + (L(f"：{detail}", f": {detail}") if detail else "")
        if not ok and fix:
            line += L(f"\n   修复：{fix}", f"\n   Fix: {fix}")
        print(line)
        if not ok and not warn_only:
            self.failed += 1
        return ok


def _run(cmd: list[str], timeout: float = 30) -> tuple[int, str]:
    """Return (exit code, text): stdout on success, stderr on failure."""
    try:
        r = subprocess.run(cmd, stdin=subprocess.DEVNULL, capture_output=True, text=True, encoding="utf-8", errors="replace",
                           timeout=timeout)
    except (OSError, subprocess.TimeoutExpired) as e:
        return -1, str(e)
    return r.returncode, (r.stdout if r.returncode == 0 else r.stderr or r.stdout).strip()


def locked_version(name: str) -> str | None:
    m = re.search(rf"^{re.escape(name)}==(\S+)$", (SKILL_CODE / "requirements.lock").read_text(encoding="utf-8"),
                  re.MULTILINE | re.IGNORECASE)
    return m.group(1) if m else None


def _mode_ok(p: Path, want: int) -> bool:
    if portable.WINDOWS:  # Windows has no Unix permission bits; the user profile is private by default
        return True
    return stat.S_IMODE(p.stat().st_mode) == want


def check_mirror(r: Report, vault: Path, mirror: Path) -> None:
    probs = paths.mirror_problems(vault, mirror)
    r.add(not probs, L("镜像路径", "Mirror path"), L("；", "; ").join(probs) or str(mirror),
          L("在本机配置里把 mirror_dir 改到 vault 之外", "Set mirror_dir in the local config to a location outside the vault"))
    if not mirror.exists():
        r.add(True, L("镜像权限", "Mirror permissions"),
              L("镜像目录尚未创建（首次运行时以 700 创建）", "mirror folder not created yet (created with mode 700 on the first run)"))
        return
    if not mirror.is_dir():
        r.add(False, L("镜像权限", "Mirror permissions"), L(f"{mirror} 不是目录", f"{mirror} is not a folder"),
              L("删除该文件或换一个 mirror_dir", "Delete that file or choose another mirror_dir"))
        return
    dirs = [d for d in [mirror, *(mirror / n for n in [*OUTPUT_DIRS.values(), "state"])]
            if d.is_dir() and not d.is_symlink()]
    bad = [str(d) for d in dirs if not _mode_ok(d, 0o700)]
    bad += [str(f) for d in dirs if d != mirror for f in (d / ".cookies", d / ".report")
            if f.is_file() and not f.is_symlink() and not _mode_ok(f, 0o600)]
    r.add(not bad, L("镜像权限", "Mirror permissions"),
          L("；", "; ").join(bad) or L("目录 700、.cookies/.report 600", "folders 700, .cookies/.report 600"),
          L("chmod 700 上述目录、chmod 600 上述文件（下一次 discover/sync 也会自动收紧）",
            "chmod 700 the folders above and chmod 600 the files above (the next discover/sync tightens them automatically)"))


def check_venv(r: Report, cfg: config.Config, want: str) -> None:
    code, out = _run([str(cfg.pferd_bin), "--version"])
    m = re.match(r"PFERD (\S+)", out)
    r.add(code == 0 and m is not None and m.group(1) == want, "PFERD",
          (out or L(f"{cfg.pferd_bin} 不存在", f"{cfg.pferd_bin} does not exist"))
          + ("" if m and m.group(1) == want else L(f"（需要 {want}）", f" (need {want})")),
          L(f"安装隔离环境：{INSTALL}", f"Install the isolated environment: {INSTALL}"))
    py = str(venv_python(cfg.pferd_bin))
    code, out = _run([py, "-I", "-c", BACKEND])
    usable = code == 0 and not re.match(r"keyring\.backends\.(fail|null)\.", out)
    r.add(usable, L("keyring 后端", "keyring backend"), out,
          L("keyring 没有可用后端：在桌面会话里运行（需要 D-Bus 与 GNOME Keyring/Secret Service），"
            f"或确认隔离环境完整：{INSTALL}",
            "keyring has no usable backend: run in a desktop session (needs D-Bus and GNOME Keyring/Secret Service), "
            f"or check that the isolated environment is complete: {INSTALL}"))
    code, out = _run([py, "-I", "-c", PYPDF])
    want_pdf = locked_version("pypdf")
    r.add(code == 0 and out == want_pdf, "pypdf", out or L("无法导入", "cannot import"),
          L(f"版本应为 {want_pdf}；{INSTALL}", f"Version should be {want_pdf}; {INSTALL}"))


def check_copies(r: Report, vault: Path) -> None:
    """The .agents copy of the code matches .claude and contains no courses/ or settings.toml."""
    for name, skip in (("ilias-sync", {"courses", "settings.toml", "dev", "__pycache__"}),
                       ("course-consolidate", {"__pycache__"})):
        src, dst = vault / ".claude/skills" / name, vault / ".agents/skills" / name
        if not dst.is_dir():
            r.add(False, L(f".agents 副本 {name}", f".agents copy {name}"), L("不存在", "missing"),
                  L(f"rsync 同步 {src} → {dst}", f"Sync with rsync: {src} -> {dst}"), warn_only=True)
            continue
        files = lambda root: {p.relative_to(root).as_posix(): p.read_bytes() for p in root.rglob("*")
                              if p.is_file() and not set(p.relative_to(root).parts) & skip}
        a, b = files(src), files(dst)
        drift = sorted(k for k in a.keys() | b.keys() if a.get(k) != b.get(k))
        extra = [x for x in ("courses", "settings.toml") if (dst / x).exists()]
        r.add(not drift and not extra, L(f".agents 副本 {name}", f".agents copy {name}"),
              L("；", "; ").join(drift[:5] + extra) or L("一致", "identical"),
              f"rsync -a --delete --exclude courses --exclude settings.toml --exclude dev {src}/ {dst}/", warn_only=True)


def doctor(vault: Path, args: argparse.Namespace) -> int:
    r = Report()
    r.add(sys.version_info >= (3, 11), "Python", sys.version.split()[0], L("需要 Python ≥ 3.11", "Python >= 3.11 is required"))
    try:
        cfg = config.load(vault, args.semester, require_local=False)
        want = config.setting(cfg.settings, "pferd", "version", str)
        t = timing(cfg)
        layout.check_settings(cfg.settings)
    except ConfigError as e:
        r.add(False, L("配置", "Config"), str(e),
              L(f"按提示修正 settings.toml、课程表或本机配置 {paths.LOCALCFG}",
                f"Fix settings.toml, the course table or the local config {paths.LOCALCFG} as indicated"))
        print(L(f"\n共 {r.failed} 项失败", f"\n{r.failed} check(s) failed"))
        return 2
    r.add(True, L("配置", "Config"), L(f"{cfg.semester}，{len(cfg.courses)} 门课", f"{cfg.semester}, {len(cfg.courses)} course(s)"))
    local = paths.LOCALCFG
    r.add(cfg.username is not None, L("本机配置", "Local config"),
          f"{local}" + ("" if cfg.username else L("（缺 username）", " (username missing)")),
          L(f"创建 {local}，内容：{config.LOCALCFG_EXAMPLE.strip()}", f"Create {local} with: {config.LOCALCFG_EXAMPLE.strip()}"))
    check_mirror(r, vault, cfg.mirror)
    check_venv(r, cfg, want)
    if cfg.username is not None:
        status, why = keyring_check(venv_python(cfg.pferd_bin), cfg.username, t["keyring_check_timeout_s"])
        r.add(status == "present", L("keyring 密码", "keyring password"),
              {"present": L("已保存", "saved"), "absent": L("未保存", "not saved")}.get(status, why),
              L("在你自己的终端运行：python3 ", "Run in your own terminal: python3 ")
              + str(SKILL_CODE / "scripts" / "ilias_sync.py") + " login")
    for c in cfg.courses:
        root = vault / "Courses" / c.local_folder
        here = root.is_dir()
        r.add(here, L(f"课程目录 {c.key}", f"Course folder {c.key}"),
              f"Courses/{c.local_folder}" + ("" if here else L(" 不存在", " does not exist")),
              L("确认 local_folder 拼写，或经用户同意后新建该目录",
                "Check the spelling of local_folder, or create the folder after the user agrees"))
        if here:
            lay = layout.resolve(root, cfg.settings, c)
            r.add(not lay.ambiguous, L(f"布局 {c.key}", f"Layout {c.key}"), L("；", "; ").join(lay.ambiguous) or
                  L("，", ", ").join(f"{k}→{v}{L('（待建）', ' (to be created)') if k in lay.to_create else ''}"
                                  for k, v in lay.dirs.items()),
                  L("先把仅大小写不同的目录合并成一个", "First merge the folders that differ only by case into one"))
            if lay.missing_extra:
                r.add(False, L(f"布局 {c.key} extra", f"Layout {c.key} extra"),
                      L(f"不存在：{', '.join(lay.missing_extra)}", f"missing: {', '.join(lay.missing_extra)}"),
                      L("修正课程表 dirs.extra", "Fix dirs.extra in the course table"), warn_only=True)
    code, out = _run([sys.executable, str(MANIFEST_SCRIPT), "--help"])
    r.add(code == 0, "source_manifest.py", str(MANIFEST_SCRIPT) if code == 0 else out,
          L("同步 course-consolidate/scripts/ 的 manifest_lib.py 与 source_manifest.py；缺失时笔记状态只能写「无法判断」",
            "Sync manifest_lib.py and source_manifest.py in course-consolidate/scripts/; if missing, the notes status can only say \"cannot tell\""))
    check_copies(r, vault)
    backend = portable.pdf_backend()
    r.add(backend is not None, L("PDF 文字提取", "PDF text extraction"),
          backend or L("缺失：学期版本识别和题目包含检查会降级", "missing: semester edition detection and the task-in-solution check are degraded"),
          L(f"安装隔离环境（自带 pypdf）：{INSTALL}；或装 poppler（pdftotext）", f"Install the isolated environment (it includes pypdf): {INSTALL}; or install poppler (pdftotext)"),
          warn_only=True)
    print(L(f"\n共 {r.failed} 项失败", f"\n{r.failed} check(s) failed") if r.failed else L("\n全部通过", "\nAll checks passed"))
    return 2 if r.failed else 0
