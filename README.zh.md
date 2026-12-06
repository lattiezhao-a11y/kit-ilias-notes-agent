# kit-ilias-notes-agent

[English](README.md) | 中文

一套给 AI 编程代理用的 skill：每周自动把 KIT ILIAS 上的新课程资料同步下来，并整合进你的课程笔记，不需要你动手。

1. **ilias-sync**：用 [PFERD](https://github.com/Garmelon/PFERD) 从 [KIT ILIAS](https://ilias.studium.kit.edu) 下载新的讲义、练习、Tutorium 和历年考卷，放进笔记库（[Obsidian](https://obsidian.md) vault，或任何放 Markdown 的文件夹）的 `Courses/<课程>/` 下。被替换的旧版文件都会先归档。
2. **PDF → Markdown**：新 PDF 用 [MinerU](https://github.com/opendatalab/MinerU) 转成 Markdown（公式转成 LaTeX，保留表格，导出图片），代理读的是文字，不是 PDF。
3. **course-consolidate**：让代理（[Claude Code](https://claude.com/claude-code) 或 [Codex](https://github.com/openai/codex)）只把新内容并进每门课的总笔记 `<课程>_complete.md` 和练习题库、考试题库，每处新增都标明出自哪份资料的哪一页。

systemd 定时器每周日自动跑完整个流程。跑完后，`latest.md` 会列出哪些课变了、哪些事需要你处理。

## 它绝不会做的事

- 不删除你的任何文件。被替换的文件进归档文件夹；每次改笔记前都先备份。
- 不索要密码，也不把密码写进文件。密码只由你在自己的终端里输入一次，存进系统 keyring。
- 不手动挪动课程文件夹里的 PDF；一切经过同步流程，有校验和白名单。
- 不重写你的笔记：只在精确的标题下插入内容；如果某门课会有标题被删掉或改名，这门课就不提交，等你确认。

## 需要什么

- Linux、macOS 或 Windows，装有 Python 3.11 以上和 `git`。`pdftotext`（poppler）可选；没有时用随附的 pypdf。
- 在 Linux 上测过。macOS 和 Windows 的代码与自动测试都支持，但每周定时功能还没在真机上试过，欢迎反馈。
- ILIAS 上没有开两步验证的 KIT 账号。
- Claude Code 或 Codex。
- MinerU（可选，但推荐）：装在 `~/.local/share/mineru/venv`，或用环境变量 `MINERU_BIN` 指定位置。它要 6–9 GB 内存，有显卡会快很多。没有 MinerU 时改用纯文本转换（没有 LaTeX 公式、表格和图片），装好 MinerU 后这些文件会自动重转。Linux 上 MinerU 在独立、限内存的 systemd 单元里跑。
- 笔记库最好是一个 git 仓库（每周自动运行时每门课单独提交一次）。

## 安装

```sh
git clone https://github.com/lattiezhao-a11y/kit-ilias-notes-agent
python3 kit-ilias-notes-agent/install.py /path/to/your/vault
```

这会把两个 skill 装进 `<vault>/.claude/skills/`（Claude Code 用）和 `<vault>/.agents/skills/`（Codex 用）。然后在笔记库里对代理说：

> 帮我设置 ilias-sync。

它会运行 `doctor`、建好 PFERD 的运行环境、问你的 KIT 用户名，并请你在自己的终端里运行 `login`。接着：

> 把 Algorithmen I 加进同步。

> 同步 ILIAS。

每门课第一次同步只出报告。你看过报告后，代理才会把这门课切换到 `apply`（真正导入）。

**笔记用什么语言。** 默认每门课用它讲义的语言写：德语讲义写德语笔记，英语讲义写英语笔记。代理会在每门课第一次同步后识别一次并告诉你；你可以逐门课改（`ilias_sync.py language <key> --set English`），也可以用 `note_language` 给所有课定一种语言。原题题面和官方答案始终保留原文，不翻译。

**笔记风格。** 笔记长什么样（课程总览、编号、图标、折叠什么、详略、语气）由一份风格文件决定。默认是 [`styles/detailed.md`](skills/course-consolidate/styles/detailed.md)，[`styles/compact.md`](skills/course-consolidate/styles/compact.md) 是更短的复习版。把其中一份复制到 `.claude/skills/course-consolidate/note-style.md` 再改就行。不管用哪种风格，每个公式和方法都会讲直观理解、推导思路、使用前提，并给带数字的例子（见[范例](skills/course-consolidate/references/examples/)）。

**用不用 Obsidian 都行。** 默认笔记用标准 Markdown 链接（`[文字](文件.md#标题)`，答案用 `<details>` 折叠），在 GitHub、VS Code、Typora 或任何 Markdown 阅读器里都能用。如果你用 [Obsidian](https://obsidian.md)，在第一次整合前设 `link_style = "obsidian"`，就会改用 `[[wikilink]]` 和 callout（已经写好的笔记不会自动转换）。

想让脚本提示和报告用中文、所有笔记都用中文写，在 `.claude/skills/ilias-sync/settings.toml` 里设：

```toml
language = "zh"
note_language = "中文"
```

## 每周自动运行

```sh
python3 .claude/skills/ilias-sync/automation/install.py /path/to/your/vault claude   # 或：codex
```

电脑不用一直开着：周日关机错过的，下次开机或登录后补跑。

- **第一阶段**，每周日 03:00：同步所有 `apply` 的课，自动归类 `_neu/`，开始把 PDF 转成 Markdown。
- **第二阶段**，第一阶段结束后自动开始：用 [`weekly_integrate_prompt.md`](skills/ilias-sync/automation/weekly_integrate_prompt.md) 运行 `claude -p` 或 `codex exec`。代理先等转换完成，再一门一门整合、提交、推送，最后写 `latest.md`，里面有一节「需要你处理」。无人值守时它不会提问。

| 系统 | 定时工具 | 补跑方式 | 日志 |
| --- | --- | --- | --- |
| Linux | systemd 用户定时器 `ilias-weekly-sync.timer` | `Persistent=true` | `journalctl --user -u ilias-weekly-sync -u ilias-weekly-integrate` |
| macOS | launchd 代理 `ilias-sync.weekly` | 登录时也启动；本周已跑过就跳过 | `~/.local/state/ilias-sync/weekly.log` |
| Windows | 任务计划程序「ILIAS weekly sync」 | 登录时也启动；本周已跑过就跳过 | `%USERPROFILE%\.local\state\ilias-sync\weekly.log` |

不带最后那个参数时只装第一阶段；第二阶段可以手动跑，或用任何你喜欢的定时工具配同一份提示词。macOS 和 Windows 上，第一阶段成功后才跑第二阶段；同步失败的话，下次登录时重试。

定时运行时你需要已登录（密码在 keyring 里，keyring 要解锁）。

## 配置

见 [docs/configuration.md](docs/configuration.md)（英文）。`.claude/skills/ilias-sync/settings.toml` 里最重要的几项：

```toml
language = "en"               # 脚本提示和报告的语言："en" 或 "zh"
note_language = "course"      # "course" = 每门课用它自己的语言；或给所有课定一种，如 "中文"
link_style = "markdown"       # "markdown" 或 "obsidian"
[paths]
mirror_dir  = "~/ilias-mirror"        # PFERD 下载镜像，必须在笔记库之外
report_dir  = "ilias-sync/reports"    # 同步报告
archive_dir = "ilias-sync/archive"    # 被替换的旧版文件
changes_dir = "ilias-sync/changes"    # 每门课的改动清单和每周的 latest.md
```

## 翻译 skill

代码是双语的：每条提示都写成 `L("中文", "English")`。`SKILL.md` 是英文的。如果你在笔记库里保留一份翻译过的 `SKILL.md`，更新代码时用 `python3 install.py <vault> --code-only`（保留你的 SKILL.md、提示词、references 和配置），再检查译文是否还覆盖同样的命令：

```sh
python3 tools/check_skill_parity.py skills/ilias-sync/SKILL.md <vault>/.claude/skills/ilias-sync/SKILL.md
```

## 测试

```sh
python3 -m unittest discover -s tests
cd skills/ilias-sync && PYTHONPATH=scripts python3 -m unittest discover -s tests
cd skills/course-consolidate && PYTHONPATH=scripts python3 -m unittest discover -s tests
```

每次推送时 GitHub Actions 会在 Linux、macOS、Windows 上各跑一遍。测试用假的 PFERD 和临时文件夹，不会连 ILIAS，也不会碰你的笔记库。

## 局限

- 只支持 KIT ILIAS（PFERD 的 `kit-ilias-web` 爬虫）。
- `Courses/<课程>/` 下的目录结构（Vorlesung、Uebung、Altklausur）按德语课程资料设计；其他结构可以在课程表里用 `dirs` 逐门课映射。
- 整合质量取决于代理。请看改动清单，尤其是标了「非官方」或「存疑」的条目。

## 致谢

- [PFERD](https://github.com/Garmelon/PFERD)（MIT 许可证，作者 Garmelon 及贡献者）负责从 ILIAS 下载所有文件。
- [MinerU](https://github.com/opendatalab/MinerU)（Apache 2.0 加附加条款，OpenDataLab 开发）负责把 PDF 转成 Markdown。

两者都由你自己另外安装；本仓库不包含它们的任何代码。

## 许可证

MIT
