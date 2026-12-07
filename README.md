# kit-ilias-notes-agent

English | [中文](README.zh.md)

Turn new KIT ILIAS slides into Markdown course notes with source-page links, and group exercises and past exam questions by topic. [Read a sample note on conjugate gradients](skills/course-consolidate/references/examples/formula.md).

```text
ILIAS course → download PDFs → convert to Markdown → update notes and question banks
```

## Try one course

You'll need a KIT account without ILIAS two-factor authentication, Git, Python 3.11 or later, and Claude Code or Codex. Run these commands in a terminal to create a separate notes folder and install the skills. On Windows with the Python launcher, use py in place of python3.

```sh
git clone https://github.com/lattiezhao-a11y/kit-ilias-notes-agent
git init my-course-notes
python3 kit-ilias-notes-agent/install.py my-course-notes
```

Open Claude Code or Codex in `my-course-notes` and give it these prompts in order:

1. **Set up ilias-sync.** Follow the instructions to log in from your own terminal.
2. **Add COURSE NAME to the sync.** Use the name of a course you take on ILIAS.
3. **Sync ILIAS.** The first run produces a report. Once the files listed look right, ask the agent to enable apply mode for that course and sync again.

When you first build notes, the agent asks about your preferences and shows you a pilot section. [Note preferences, weekly automation and platform limitations](docs/usage.md)

## Help improve the project

Got stuck on your first try? Search [Issues](https://github.com/lattiezhao-a11y/kit-ilias-notes-agent/issues), then choose **New issue** if nobody has reported it. English and Chinese are welcome. Tell us which step you tried, what you expected and what happened. For a suggestion, describe one task you'd like to make easier. Remove account details, session information and private course material from logs.

To contribute a documentation or code change, fork the repository, edit a branch in your fork and open a pull request explaining which problem your change solves.

[MIT License](LICENSE)
