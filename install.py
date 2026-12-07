#!/usr/bin/env python3
"""Install or update the skills in a notes vault (Linux, macOS and Windows).

    python3 install.py <vault>              bilingual guided setup in a terminal; copy skills only if noninteractive
    python3 install.py <vault> --wizard     explicitly run guided setup (also accepts piped answers)
    python3 install.py <vault> --code-only  update only code, tests and automation templates; keep SKILL.md, the
                                            weekly prompt, references/, settings.toml and course tables
                                            (e.g. translated copies)

Existing settings.toml and course tables are never overwritten. Nothing in the vault is deleted.
"""
import os
import platform
import subprocess
import shutil
import sys
from pathlib import Path

SRC = Path(__file__).resolve().parent / "skills"
SKILLS = ("ilias-sync", "course-consolidate")
ALWAYS_SKIP = {"__pycache__", "settings.toml", "courses"}
CODE_ONLY_SKIP = {"SKILL.md", "weekly_integrate_prompt.md", "references"}


def copy(src: Path, dest: Path, skip: set[str]) -> None:
    for item in src.iterdir():
        if item.name in skip:
            continue
        target = dest / item.name
        if item.is_dir():
            target.mkdir(parents=True, exist_ok=True)
            copy(item, target, skip)
        else:
            shutil.copy2(item, target)


def install(vault: Path, code_only: bool = False) -> None:
    skip = ALWAYS_SKIP | (CODE_ONLY_SKIP if code_only else set())
    for tree in (".claude/skills", ".agents/skills"):
        for skill in SKILLS:
            dest = vault / tree / skill
            dest.mkdir(parents=True, exist_ok=True)
            copy(SRC / skill, dest, skip)
            # Configuration lives only in .claude/skills; copy the defaults once.
            if tree == ".claude/skills":
                if (SRC / skill / "settings.toml").exists() and not (dest / "settings.toml").exists():
                    shutil.copy2(SRC / skill / "settings.toml", dest / "settings.toml")
                if (SRC / skill / "courses").is_dir() and not (dest / "courses").exists():
                    shutil.copytree(SRC / skill / "courses", dest / "courses",
                                    ignore=shutil.ignore_patterns("__pycache__"))


def choose(prompt, options):
    while True:
        answer = input(prompt + " ").strip().lower()
        if answer in options:
            return answer


def env_tool(folder, name):
    return folder / ("Scripts" if os.name == "nt" else "bin") / (name + (".exe" if os.name == "nt" else ""))


def prepare_env(folder, packages):
    python = env_tool(folder, "python")
    if not python.is_file():
        subprocess.run([sys.executable, "-m", "venv", folder], check=True)
    subprocess.run([python, "-m", "pip", "install", *packages], check=True)


def setup_mineru(folder):
    custom = os.environ.get("MINERU_BIN")
    binary = Path(custom).expanduser() if custom else env_tool(folder, "mineru")
    if not binary.is_file() and not custom:
        prepare_env(folder, ["mineru==4.2.3"])
    # Try the actual local parse path before changing an existing installation.
    converter = SRC / "course-consolidate/scripts/pdf_to_md.py"
    sample = Path(__file__).with_name("tools") / "setup-sample.pdf"

    def probe():
        if not binary.is_file():
            raise FileNotFoundError(binary)
        run = subprocess.run([sys.executable, converter, sample, "--timeout", "240"],
                             env={**os.environ, "MINERU_BIN": str(binary)}, capture_output=True)
        if run.returncode:
            print(run.stderr.decode("utf-8", errors="replace"), file=sys.stderr)
        return run.returncode == 0 and b"course notes sample" in run.stdout.lower()

    if probe():
        return
    kit = binary.with_name("mineru-kit" + binary.suffix)
    for action in ("download", "verify"):
        subprocess.run([kit, "models", action, "--tier", "basic"], check=True)
    for key, value in (("managed_tier", "basic"), ("mode", "managed")):
        subprocess.run([binary, "config", "set", "parse_server.local." + key, value], check=True)
    subprocess.run([binary, "server", "restart"], check=True)
    if not probe():
        raise RuntimeError("MinerU PDF → Markdown")


def detect_memory_gib():
    try:
        if platform.system() == "Darwin":
            size = subprocess.check_output(["sysctl", "-n", "hw.memsize"], timeout=8)
        elif os.name == "nt":
            size = subprocess.check_output(["powershell", "-NoProfile", "-Command",
                                            "(Get-CimInstance Win32_ComputerSystem).TotalPhysicalMemory"], timeout=8)
        else:
            size = os.sysconf("SC_PHYS_PAGES") * os.sysconf("SC_PAGE_SIZE")
        if int(size) > 0:
            return int(size) / (1024 ** 3)
    except (AttributeError, ValueError, OSError, subprocess.SubprocessError):
        pass
    return None


def wizard(vault):
    zh = choose("Language / 语言   1 English   2 中文 [1/2]", {"1", "2"}) == "2"
    def msg(en, cn):
        return cn if zh else en

    print(msg("Computer:", "电脑系统："), platform.system(), platform.machine())
    inspect = choose(msg("Check installed memory automatically? 1 Yes   2 Enter manually [1/2]",
                         "自动检测电脑内存？ 1 自动检测   2 手动填写 [1/2]"), {"1", "2"})
    memory = detect_memory_gib() if inspect == "1" else None
    if memory is None:
        ram = choose(msg("Installed RAM? 1 Under 16 GB   2 At least 16 GB   3 Unsure [1/2/3]",
                         "你的电脑内存多大？ 1 不足 16 GB   2 至少 16 GB   3 不清楚 [1/2/3]"), {"1", "2", "3"})
        enough_memory = ram == "2"
    else:
        print(msg("Detected memory:", "检测到的内存："), f"{memory:.1f} GiB")
        enough_memory = round(memory) >= 16
    material = choose(msg("Your PDFs? 1 Mostly selectable text   2 Many formulas, tables, scans or figures [1/2]",
                          "你的课件？ 1 主要是可复制文字   2 公式、表格、扫描页或图片较多 [1/2]"), {"1", "2"})
    print(msg("Save tokens by reusing Markdown: the agent can read relevant sections instead of repeatedly reading entire PDFs.",
              "节省 token：课件转成 Markdown 后可以反复使用，助手只需读取相关章节，通常比反复读取整份 PDF 更省 token。"))
    if enough_memory and material == "2":
        print(msg("Recommended: MinerU.", "推荐使用 MinerU。"))
    else:
        print(msg("Recommended starting point: lightweight text extraction.", "建议先用轻量文字提取。"))
    print(msg("MinerU preserves formulas as LaTeX, table structure and figures, and recognizes scanned text. Local setup may download models. Basic mode can run on CPU.",
              "MinerU 可把公式转成 LaTeX、保留表格结构、提取插图，并识别扫描文字。首次设置可能下载模型，基础模式支持 CPU。"))
    mode = choose(msg("Install sync dependencies with: 1 Lightweight   2 Local MinerU [1/2]",
                      "安装同步依赖并选择转换模式：1 轻量模式   2 本地 MinerU [1/2]"), {"1", "2"})
    root = Path.home() / ".local/share"
    try:
        prepare_env(root / "ilias-sync/venv", ["-r", SRC / "ilias-sync/requirements.lock"])
        if mode == "2":
            setup_mineru(root / "mineru/venv")
        config = vault / ".claude/skills"
        new_settings = [config / skill / "settings.toml" for skill in SKILLS
                        if not (config / skill / "settings.toml").exists()]
        install(vault)
        if zh:
            for path in new_settings:
                path.write_text(path.read_text(encoding="utf-8").replace('language = "en"', 'language = "zh"', 1), encoding="utf-8")
        marker = config / "course-consolidate" / ".text-only"
        if mode == "1":
            marker.touch()
        else:
            marker.unlink(missing_ok=True)
    except (OSError, RuntimeError, subprocess.SubprocessError) as exc:
        print(msg("Setup incomplete. Fix the error below and rerun the installer.",
                  "安装未完成。请根据下面的错误处理后重新运行安装器。"), exc, file=sys.stderr)
        return 1
    print(msg("Installed. Open your agent in the vault and ask: Set up ilias-sync. Enter your KIT password in your own terminal.",
              "安装完成。在笔记目录打开助手，告诉它「帮我设置 ilias-sync」。请在自己的终端输入 KIT 密码。"))
    return 0


def main(argv=None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if not argv or len(argv) > 2 or (len(argv) == 2 and argv[1] not in ("--code-only", "--wizard")):
        print(__doc__, file=sys.stderr)
        return 2
    vault = Path(argv[0]).resolve()
    if not vault.is_dir():
        print(f"not a folder: {vault}", file=sys.stderr)
        return 2
    if argv[1:] == ["--wizard"] or (not argv[1:] and sys.stdin.isatty()):
        return wizard(vault)
    install(vault, code_only=len(argv) == 2)
    print(f"Installed into {vault / '.claude' / 'skills'} and {vault / '.agents' / 'skills'}.")
    print(f"Next: in {vault}, ask your agent to 'set up ilias-sync', then 'set up my note style'.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
