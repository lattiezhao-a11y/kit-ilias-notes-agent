# kit-ilias-notes-agent

[English](README.md) | 中文

把 KIT ILIAS 的新讲义整理成可追溯到原页的 Markdown 笔记，把练习和往年考题按主题归档。想先看看笔记是否适合自己？[读一段共轭梯度法的笔记样例](skills/course-consolidate/references/examples/formula.md)。

```text
ILIAS 课程 → 下载 PDF → 转成 Markdown → 更新课程笔记和题库
```

## 先试一门课

需要未启用 ILIAS 双因素认证的 KIT 账号、Git、Python 3.11 或更高版本，以及 Claude Code 或 Codex。在终端依次执行下面三行，创建一个独立的笔记目录并安装。Windows 上如果使用 Python 启动器，把 python3 换成 py。

```sh
git clone https://github.com/lattiezhao-a11y/kit-ilias-notes-agent
git init my-course-notes
python3 kit-ilias-notes-agent/install.py my-course-notes
```

在 `my-course-notes` 目录启动 Claude Code 或 Codex，依次告诉它：

1. **帮我设置 ilias-sync。** 按提示在自己的终端登录。
2. **把我的课程〈课程名〉加入同步。** 换成你在 ILIAS 里看到的课程名称。
3. **同步 ILIAS。** 第一次会生成报告。确认列出的是你要的资料后，再让助手为这门课启用写入并同步。

第一次整理笔记时，助手会询问你的偏好，并给你一小节试读。[笔记设置、每周自动运行与平台限制](docs/usage.zh.md)

## 参与改进

第一次用就卡住了？这正是值得反馈的问题。在 [Issues](https://github.com/lattiezhao-a11y/kit-ilias-notes-agent/issues) 搜一下；如果没人提过，点 **New issue**。中文或英文都可以。写下你在哪一步、预期看到什么、实际看到了什么。提建议时，举一个你想完成的具体任务就够了。贴日志前请删掉账号、会话信息和私人课程资料。

想直接改一处说明或代码？Fork 仓库，在自己的分支修改，再向本项目提交 Pull Request，说明改动解决了什么问题。

[MIT License](LICENSE)
