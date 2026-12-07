# 使用指南

[返回首页](../README.zh.md)

## 前后对比

讲义原文（Numerik，共轭梯度法）：

![讲义：cg 法只有一串公式](images/cg-before.png)

整理进笔记后（节选，英文；完整一节见 [references/examples/formula.md](../skills/course-consolidate/references/examples/formula.md)）：

![笔记：一句话主线、直觉、推导思路、算例和常见错误](images/cg-after.png)

## 笔记设置

**笔记用什么语言。** 默认每门课用它讲义的语言写：德语讲义写德语笔记，英语讲义写英语笔记。代理会在每门课第一次同步后识别一次并告诉你；你可以逐门课改（`ilias_sync.py language <key> --set English`），也可以用 `note_language` 给所有课定一种语言。原题题面和官方答案始终保留原文，不翻译。

**笔记风格。** 笔记长什么样（课程总览、编号、图标、折叠什么、详略、语气）由一份风格文件决定。默认是 [`styles/detailed.md`](../skills/course-consolidate/styles/detailed.md)，[`styles/compact.md`](../skills/course-consolidate/styles/compact.md) 是更短的复习版。风格问答（[问题清单](../skills/course-consolidate/references/style-interview.md)，英文）会写出你自己的 `.claude/skills/course-consolidate/note-style.md`；也可以把一份预设复制过去手动改。不管用哪种风格，每个公式和方法都会讲直观理解、推导思路、使用前提，并给带数字的例子（见[范例](../skills/course-consolidate/references/examples/)）。

**用不用 Obsidian 都行。** 默认笔记用标准 Markdown 链接（`[文字](文件.md#标题)`，答案用 `<details>` 折叠），在 GitHub、VS Code、Typora 或任何 Markdown 阅读器里都能用。如果你用 [Obsidian](https://obsidian.md)，在第一次整合前设 `link_style = "obsidian"`，就会改用 `[[wikilink]]` 和 callout（已经写好的笔记不会自动转换）。

想让脚本提示和报告用中文、所有笔记都用中文写，在 `.claude/skills/ilias-sync/settings.toml` 里设：

```toml
language = "zh"
note_language = "中文"
```

## 怎么运作

1. **ilias-sync**：用 PFERD 从 [KIT ILIAS](https://ilias.studium.kit.edu) 下载新的讲义、练习、Tutorium 和历年考卷，放进笔记库（[Obsidian](https://obsidian.md) vault，或任何放 Markdown 的文件夹）的 `Courses/<课程>/` 下。被替换的旧版文件都会先归档。
2. **PDF → Markdown**：新 PDF 用 [MinerU](https://github.com/opendatalab/MinerU) 转成 Markdown（公式转成 LaTeX，保留表格，导出图片），代理读的是文字，不是 PDF。
3. **course-consolidate**：让代理只把新内容并进每门课的总笔记 `<课程>_complete.md` 和题库，每处新增都标明出自哪份资料的哪一页。

你电脑上的定时程序（Linux 用 systemd，macOS 用 launchd，Windows 用任务计划程序）每周日启动整个流程。

## 它绝不会做的事

- 不删除你的任何文件。被替换的文件进归档文件夹；每次改笔记前都先备份。
- 不索要密码，也不把密码写进文件。密码只由你在自己的终端里输入一次，存进系统 keyring。
- 不手动挪动课程文件夹里的 PDF；一切经过同步流程，有校验和白名单。
- 不重写你的笔记：只在精确的标题下插入内容；如果某门课会有标题被删掉或改名，这门课就不提交，等你确认。

## 每周自动运行

```sh
python3 .claude/skills/ilias-sync/automation/install.py /path/to/your/vault claude   # 或：codex
```

电脑不用一直开着：周日关机错过的，下次开机或登录后补跑。

- **第一阶段**，每周日 03:00：同步所有 `apply` 的课，自动归类 `_neu/`，开始把 PDF 转成 Markdown。
- **第二阶段**，第一阶段结束后自动开始：用 [`weekly_integrate_prompt.md`](../skills/ilias-sync/automation/weekly_integrate_prompt.md) 运行 `claude -p` 或 `codex exec`。代理先等转换完成，再一门一门整合、提交、推送，最后写 `latest.md`，里面有一节「需要你处理」。无人值守时它不会提问。

| 系统 | 定时工具 | 补跑方式 | 日志 |
| --- | --- | --- | --- |
| Linux | systemd 用户定时器 `ilias-weekly-sync.timer` | `Persistent=true` | `journalctl --user -u ilias-weekly-sync -u ilias-weekly-integrate` |
| macOS | launchd 代理 `ilias-sync.weekly` | 登录时也启动；本周已跑过就跳过 | `~/.local/state/ilias-sync/weekly.log` |
| Windows | 任务计划程序「ILIAS weekly sync」 | 登录时也启动；本周已跑过就跳过 | `%USERPROFILE%\.local\state\ilias-sync\weekly.log` |

不带最后那个参数时只装第一阶段；第二阶段可以手动跑，或用任何你喜欢的定时工具配同一份提示词。macOS 和 Windows 上，第一阶段成功后才跑第二阶段；同步失败的话，下次登录时重试。

定时运行时你需要已登录（密码在 keyring 里，keyring 要解锁）。

## 配置

见 [docs/configuration.md](configuration.md)（英文）。`.claude/skills/ilias-sync/settings.toml` 里最重要的几项：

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
(cd skills/ilias-sync && PYTHONPATH=scripts python3 -m unittest discover -s tests)
(cd skills/course-consolidate && PYTHONPATH=scripts python3 -m unittest discover -s tests)
```

每次推送时 GitHub Actions 会在 Linux、macOS、Windows 上各跑一遍。测试用假的 PFERD 和临时文件夹，不会连 ILIAS，也不会碰你的笔记库。

## 局限

- 只支持 KIT ILIAS（PFERD 的 `kit-ilias-web` 爬虫），而且 ILIAS 账号不能开两步验证。
- 需要 Claude Code 或 Codex，套餐要够每周运行；某周几门课都有大量新资料时，整合会用掉不少额度。
- 只在 Linux 上日常使用过。macOS 和 Windows 通过了自动测试，但每周定时还没在真机上跑过。
- 每周运行只有在你登录电脑时才能登录 ILIAS（keyring 要处于解锁状态）。
- `Courses/<课程>/` 下的目录结构（Vorlesung、Uebung、Altklausur）按德语课程资料设计；其他结构可以在课程表里用 `dirs` 逐门课映射。
- 整合质量取决于代理。请看改动清单，尤其是标了「非官方」或「存疑」的条目。

## 致谢

- [PFERD](https://github.com/Garmelon/PFERD)（MIT 许可证，作者 Garmelon 及贡献者）负责从 ILIAS 下载所有文件。
- [MinerU](https://github.com/opendatalab/MinerU)（Apache 2.0 加附加条款，OpenDataLab 开发）负责把 PDF 转成 Markdown。

安装向导会安装 PFERD，并提供本地 MinerU 选项。
