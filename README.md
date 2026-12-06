# kit-ilias-notes-agent

English | [中文](README.zh.md)

**Every Sunday, new lecture slides turn themselves into your own set of course notes.**

For KIT students. You keep studying; your agent ([Claude Code](https://claude.com/claude-code) or [Codex](https://github.com/openai/codex)) fetches what was uploaded to ILIAS this week and works it into notes that explain things, in the style you want.

*KIT slides are endless, dense, and don't speak human. So let them turn into notes that look the way you like, automatically.*

## Why use it

- **Your notes, your way.** Before the first note, the agent interviews you: what the notes are for (learning or revising), a note you already like, how much structure, what to fold, how many examples, proofs or not, tone, what you can't stand. It turns the answers into a style file, shows you a pilot section from one of your courses, and adjusts it until you say it fits. Every later note follows it. Two presets (detailed and compact) are the starting points; you can redo the interview any time.
- **Zero effort.** It runs on its own every Sunday. If your laptop was off, the run is caught up at the next boot or login. Afterwards `latest.md` tells you which courses changed and what needs your attention.
- **Notes you can learn from, not formula dumps.** Every formula and method follows the same chain: the problem it solves → an intuition or picture → the idea of the derivation → the formula with every symbol explained → when to use it → a worked example with numbers → common mistakes. Related methods get a comparison table. Each note is checked twice: a script counts what can be counted (no formula without an introducing sentence, a source page for every addition), and a second agent reads it as a beginner and flags every sentence it cannot follow.
- **Exercises and old exams sorted by topic.** Tasks from exercise sheets, tutorials and old exams go into question banks grouped by topic, and each section of your notes links to the tasks that practise it.

## Before and after

What the lecture slide gives you (Numerik, conjugate gradients, slide 11, as extracted):

> **Hauptidee.** Löse iterativ eindimensionale quadratische Minimierungsprobleme: Gegeben: Suchrichtung $d^k$ und Iterierte $x^k$. Gesucht: $\alpha$ mit $\Phi(x^k+\alpha d^k)$ minimal und neue Suchrichtung $d^{k+1}$ mit $\langle d^{k+1},d^k\rangle_A=0$. Setze: $x^{k+1}=x^k+\alpha_kd^k$ mit $\alpha_k=\frac{\langle r^k,d^k\rangle}{\langle d^k,d^k\rangle_A}$ und $d^{k+1}=r^{k+1}+\beta_kd^k$ mit $\beta_k=-\frac{\langle r^{k+1},d^k\rangle_A}{\langle d^k,d^k\rangle_A}$.

What ends up in your notes (excerpt; full section in [references/examples/formula.md](skills/course-consolidate/references/examples/formula.md)):

> **Main line in one sentence:** turn $Ax=b$ into "find the lowest point of the bowl-shaped function $\Phi$", then walk to the lowest point along mutually conjugate directions, each direction only once, so at most $N$ steps are needed.
>
> This section uses one example throughout: $A=\begin{pmatrix}1&-1\\-1&3\end{pmatrix}$, $b=\begin{pmatrix}1\\1\end{pmatrix}$, solution $x^*=(2,1)$.
>
> **Intuition.** The gradient of $\Phi(x)=\tfrac12x^\top Ax-x^\top b$ is $Ax-b$, so the lowest point of $\Phi$ and the solution of $Ax=b$ are the same point. […] In a long, narrow elliptical bowl, steepest descent **zigzags**: the second step spoils what the first step had already optimised.
>
> **Derivation idea.** 1. A round bowl is easy: walk along $x_1$, then along $x_2$, and the second walk does not spoil the first, because the directions are perpendicular. 2. Make the elliptical bowl round first: directions that are perpendicular in the round coordinates satisfy $u^\top Av=0$ in the original ones. Such directions are called **conjugate**. […]
>
> **Worked example, common mistakes, steepest descent vs. cg table** follow.

## Why not just …

| Instead of this tool | What you'd be missing |
| --- | --- |
| [PFERD](https://github.com/Garmelon/PFERD) alone | It downloads files, and that's all. Nobody reads them, files replaced versions or updates your notes. This tool uses PFERD for the download and does the rest. |
| Uploading PDFs to ChatGPT or NotebookLM | You do it by hand, every week, for every course. You get a new summary each time instead of one note that grows; nothing links back to the page it came from, and old exams aren't sorted by topic. |
| Writing the notes yourself | Best for learning, and slow. Here the agent writes the first version and you spend the time on understanding and the questions it marks for you. |
| Shared summaries from other students | Usually for an older semester, in someone else's style, and never updated when the slides change. |

## How it works

1. **ilias-sync** downloads new lecture slides, exercise sheets, tutorials and old exams from [KIT ILIAS](https://ilias.studium.kit.edu) with PFERD, files them into `Courses/<course>/` in your notes vault (an [Obsidian](https://obsidian.md) vault or any folder of Markdown files), and archives the old version of every file it replaces.
2. **PDF → Markdown**: new PDFs are converted with [MinerU](https://github.com/opendatalab/MinerU) (formulas as LaTeX, tables kept, images exported), so the agent reads text instead of PDFs.
3. **course-consolidate** lets the agent merge only what is new into one note per course (`<course>_complete.md`) and into the question banks, with a link to the source page for every addition.

A scheduler on your computer (systemd on Linux, launchd on macOS, Task Scheduler on Windows) starts all of this every Sunday.

## What it never does

- It never deletes your files. Replaced files go to an archive folder; notes are backed up before every change.
- It never asks for or stores your password in files. You enter it once, in your own terminal, into the system keyring.
- It doesn't touch the PDFs in your course folders by hand; everything goes through the sync with checks and an allow-list.
- It doesn't rewrite your notes: changes are inserted at exact headings, and a run stops for a course if a heading would disappear.

## Requirements

- Linux, macOS or Windows, with Python 3.11+ and `git`. Optional: `pdftotext` (poppler); without it the bundled pypdf is used.
- A KIT account without two-factor authentication on ILIAS.
- Claude Code or Codex.
- MinerU for PDF → Markdown (optional but recommended): install it into `~/.local/share/mineru/venv` or point `MINERU_BIN` at it. It needs 6–9 GB of RAM; a GPU makes it much faster. Without MinerU a plain-text conversion is used (no LaTeX formulas, tables or images); those files are converted again automatically once MinerU is installed. On Linux MinerU runs in its own memory-limited systemd unit.
- Your vault should be a git repository (the weekly run commits each course separately).

## Install

```sh
git clone https://github.com/lattiezhao-a11y/kit-ilias-notes-agent
python3 kit-ilias-notes-agent/install.py /path/to/your/vault
```

This copies both skills into `<vault>/.claude/skills/` (Claude Code) and `<vault>/.agents/skills/` (Codex). Then, in your vault, ask the agent:

> Set up ilias-sync.

It runs `doctor`, creates the PFERD environment, asks for your KIT user name and tells you to run `login` in your own terminal. Then:

> Add Algorithmen I to the sync.

> Sync ILIAS.

The first sync of a course only produces a report. After you have looked at it, the agent switches the course to `apply`. Before it writes your first note, it asks you how your notes should look (a few rounds of numbered questions, then a pilot section); you can also start this yourself:

> Set up my note style.

**Notes language.** By default each course's notes are written in the language of its lecture slides: German slides give German notes, English slides give English notes. The agent detects this once per course and tells you; you can change it per course (`ilias_sync.py language <key> --set English`) or set one language for all courses with `note_language`. Original task texts and official solutions are never translated.

**Note style.** How notes look (course overview, numbering, icons, what gets folded, amount of detail, tone) comes from a style file. The default is [`styles/detailed.md`](skills/course-consolidate/styles/detailed.md); [`styles/compact.md`](skills/course-consolidate/styles/compact.md) is a shorter revision style. The style interview ([questions](skills/course-consolidate/references/style-interview.md)) writes your own `.claude/skills/course-consolidate/note-style.md`; you can also copy a preset there and edit it by hand. Whatever the style, every formula and method is explained with its intuition, derivation idea, prerequisites and a worked example ([reference sections](skills/course-consolidate/references/examples/)).

**Obsidian or not.** Notes use standard Markdown links by default (`[text](file.md#heading)`, `<details>` for collapsed solutions), so they work on GitHub, in VS Code, Typora or any Markdown viewer. If you use [Obsidian](https://obsidian.md), set `link_style = "obsidian"` to get `[[wikilinks]]` and callouts instead, before the first integration (existing notes are not converted).

## Weekly automation

```sh
python3 .claude/skills/ilias-sync/automation/install.py /path/to/your/vault claude   # or: codex
```

The computer does not need to be on all the time: a Sunday missed while it was off is caught up after the next boot or login.

- **Stage 1**, Sundays 03:00: sync all `apply` courses, sort `_neu/`, start the PDF → Markdown conversion.
- **Stage 2**, when stage 1 ends: runs `claude -p` or `codex exec` with [`weekly_integrate_prompt.md`](skills/ilias-sync/automation/weekly_integrate_prompt.md). The agent waits for the conversion, integrates course by course, commits and pushes, and writes `latest.md` with a "Needs your attention" section. It never asks questions while unattended.

| System | Scheduler | Catch-up | Logs |
| --- | --- | --- | --- |
| Linux | systemd user timer `ilias-weekly-sync.timer` | `Persistent=true` | `journalctl --user -u ilias-weekly-sync -u ilias-weekly-integrate` |
| macOS | launchd agent `ilias-sync.weekly` | also starts at login; skipped if this week already ran | `~/.local/state/ilias-sync/weekly.log` |
| Windows | Task Scheduler task "ILIAS weekly sync" | also starts at logon; skipped if this week already ran | `%USERPROFILE%\.local\state\ilias-sync\weekly.log` |

Without the agent argument only stage 1 is installed; run stage 2 yourself or from any scheduler with the same prompt. On macOS and Windows stage 2 runs only after a successful stage 1; a failed sync is retried at the next login.

The scheduled run can only log in to ILIAS while your keyring is unlocked, i.e. while you are logged in.

## Configuration

See [docs/configuration.md](docs/configuration.md). The most important settings in `.claude/skills/ilias-sync/settings.toml`:

```toml
language = "en"               # script messages and reports: "en" or "zh"
note_language = "course"      # "course" = each course in its own language, or one language for all, e.g. "English"
link_style = "markdown"       # "markdown" or "obsidian"
[paths]
mirror_dir  = "~/ilias-mirror"
report_dir  = "ilias-sync/reports"
archive_dir = "ilias-sync/archive"
changes_dir = "ilias-sync/changes"
```

## Translating the skills

The code is bilingual: every message is written as `L("中文", "English")`. The `SKILL.md` files are English. If you keep a translated `SKILL.md` in your vault, update the code with `python3 install.py <vault> --code-only` (it keeps your SKILL.md, prompt, references and settings) and check that your translation still covers the same commands:

```sh
python3 tools/check_skill_parity.py skills/ilias-sync/SKILL.md <vault>/.claude/skills/ilias-sync/SKILL.md
```

## Tests

```sh
python3 -m unittest discover -s tests
cd skills/ilias-sync && PYTHONPATH=scripts python3 -m unittest discover -s tests
cd skills/course-consolidate && PYTHONPATH=scripts python3 -m unittest discover -s tests
```

GitHub Actions runs them on Linux, macOS and Windows for every push.

The tests use a fake PFERD and temporary folders; they don't touch ILIAS or your vault.

## Limitations

- KIT ILIAS only (PFERD's `kit-ilias-web` crawler), and only for accounts without two-factor authentication on ILIAS.
- You need Claude Code or Codex with a plan that covers the weekly run; integrating a busy week for several courses uses a fair amount of the agent's quota.
- Used daily on Linux only. macOS and Windows pass the automated tests, but the weekly scheduler there has not run on a real machine yet.
- The weekly run logs in to ILIAS only while you are logged in to your computer (the keyring has to be unlocked).
- The layout under `Courses/<course>/` (Vorlesung, Uebung, Altklausur) follows German course material; other layouts can be mapped per course with `dirs`.
- The integration quality depends on the agent. Review the change lists, especially entries marked as unofficial or doubtful.

## Acknowledgements

- [PFERD](https://github.com/Garmelon/PFERD) (MIT) by Garmelon and contributors does all the downloading from ILIAS.
- [MinerU](https://github.com/opendatalab/MinerU) (Apache 2.0 with additional terms) by OpenDataLab converts PDFs to Markdown.

Both are installed separately by you; this repository contains none of their code.

## License

MIT
