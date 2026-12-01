"""Render the PFERD config from the template, the course table and the local config."""
import os
import re
import tempfile
from pathlib import Path

from .i18n import L
from .config import CONTROL_RE, Config, ConfigError, Course, setting, setting_num

TEMPLATE = Path(__file__).resolve().parents[2] / "pferd.base.cfg"
PLACEHOLDER_RE = re.compile(r"@(MIRROR|USERNAME|REDOWNLOAD|TASK_DELAY|TRANSFORM)@")
REDOWNLOAD = ("never", "never-smart", "always", "always-smart")
RULE_INDENT = "    "


def quote(title: str) -> str:
    return '"' + title.replace("\\", "\\\\").replace('"', '\\"') + '"'


def ini_value(what: str, v: str) -> str:
    if CONTROL_RE.search(v) or v.strip() != v or not v:
        raise ConfigError(L(f"{what} 不能为空、不能含控制字符或首尾空白（ConfigParser 会改写它）：{v!r}", f"{what} must not be empty and must not contain control characters or leading/trailing whitespace (ConfigParser would rewrite it): {v!r}"))
    return v


def transform_lines(semester: str, courses: list[Course]) -> list[str]:
    lines = []
    for c in courses:
        for s in c.sources:
            if CONTROL_RE.search(s.title) or "/" in s.title or s.title.strip() != s.title or s.title in (".", ".."):
                raise ConfigError(L(f"课程 {c.key} 的标题 {s.title!r} 不可能是 PFERD 目录名（PFERD 会把 / 换成 - 并去掉首尾空白），"
                                    "请填 discover 输出的原样标题",
                                    f"Title {s.title!r} of course {c.key} cannot be a PFERD directory name (PFERD replaces / with - and strips surrounding whitespace); "
                                    "use the title exactly as discover prints it"))
            lines.append(f"{RULE_INDENT}{quote(s.title)} --> {semester}/{c.key}/{s.dir}")
    lines.append(f"{RULE_INDENT}(.*) -re-> !")
    return lines


def render(cfg: Config, courses: list[Course], full_recheck: bool = False) -> str:
    if cfg.username is None:
        raise ConfigError(L("缺少 KIT 用户名（本机配置 username），无法生成 PFERD 配置", "Missing KIT username (username in the local config), cannot generate the PFERD config"))
    redownload = setting(cfg.settings, "pferd", "redownload", str)
    if redownload not in REDOWNLOAD:
        raise ConfigError(L(f"settings.toml：[pferd].redownload = {redownload!r}，应为 {REDOWNLOAD} 之一", f"settings.toml: [pferd].redownload = {redownload!r}, expected one of {REDOWNLOAD}"))
    delay = setting_num(cfg.settings, "pferd", "task_delay", 0, 60)
    values = {
        "MIRROR": ini_value(L("镜像路径", "mirror path"), str(cfg.mirror)),
        "USERNAME": ini_value(L("用户名", "username"), cfg.username),
        "REDOWNLOAD": "always" if full_recheck else redownload,
        "TASK_DELAY": str(delay),
        "TRANSFORM": "\n".join(transform_lines(cfg.semester, courses)),
    }
    text = TEMPLATE.read_text(encoding="utf-8")
    found = PLACEHOLDER_RE.findall(text)
    if sorted(found) != sorted(values):
        raise ConfigError(L(f"{TEMPLATE} 中每个占位符应恰好出现一次，实际：{found}", f"Each placeholder in {TEMPLATE} must appear exactly once, found: {found}"))
    return PLACEHOLDER_RE.sub(lambda m: values[m.group(1)], text)


def write_private(path: Path, text: str) -> None:
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(text)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp, path)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise
