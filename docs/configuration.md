# Configuration

All configuration lives in the vault at `.claude/skills/ilias-sync/` (also when you use Codex, which reads the skills from `.agents/skills/`).

## `ilias-sync/settings.toml`

| Key | Meaning |
| --- | --- |
| `active_semester` | Selects the course table `courses/<semester>.toml`. `WS2026` = winter term 2026/27, `SS2027` = summer term 2027. |
| `language` | Language of script messages and reports: `en` or `zh`. The environment variable `STUDY_NOTES_LANG` overrides it. |
| `note_language` | Language the agent writes notes and question banks in. `"course"` (default): each course in the language of its lecture slides, detected once per course by `ilias_sync.py language <key>` and stored in the course table. Or one language name for all courses, e.g. `English`, `Deutsch`, `中文`. A course's own `note_language` in the course table always wins. |
| `link_style` | `"markdown"` (default): standard links `[text](path.md#anchor)` with GitHub-style anchors, `![](image.png)`, collapsible answers in `<details>`; works on GitHub, in VS Code, Typora and most Markdown viewers. `"obsidian"`: `[[wikilinks]]`, `![[image.png]]` and callouts. **Obsidian users should set `obsidian`.** Choose before the first integration; existing notes are not converted (`check_links.py` checks both forms). Sync reports and `latest.md` follow it too. |
| `[paths].mirror_dir` | Where PFERD keeps its download mirror. Must be outside the vault. |
| `[paths].report_dir` | Sync reports (Markdown + JSON), relative to the vault. |
| `[paths].archive_dir` | Old versions of replaced files, relative to the vault. Duplicates and non-study files sorted out of `_neu/` go to sibling folders of it. |
| `[paths].changes_dir` | Per-course change lists and the weekly `latest.md`, relative to the vault. |
| `[import]` | File types imported automatically (`auto_ext`), ignored (`ignore_ext`), and path patterns that are never imported (`ignore_patterns`, e.g. personal submission folders). |
| `[layout]` | Default folders inside a course: `Vorlesung`, `Uebung/Original`, `Altklausur/Original`. |
| `[classify]` | Regexes that decide whether a file is a lecture, exercise or exam. |
| `[guard]` | When too many files of one course would be replaced at once, the course is reported only until you confirm with `--confirm-bulk-update`. |
| `[pferd]` | PFERD version, timeouts, and `retry_delay_s` (wait before retrying a failed fetch once). |

`course-consolidate/settings.toml` has only `language` (script messages).

## Note style: `course-consolidate/note-style.md`

Optional. How notes are laid out: navigation (course overview, chapter coordinates), numbering and icons, folding, amount of detail and examples, proofs, figures, tone, and a final checklist. Without it the agent uses `styles/detailed.md`. Start from `styles/detailed.md` or `styles/compact.md`. A style cannot switch off the base rules in `course-consolidate/SKILL.md` (sources, learning chain, exact task quotes, stable headings). A new style applies to new content only; re-laying out existing notes needs an explicit request.

## Local, per-machine config: `~/.config/ilias-sync/local.toml`

```toml
username = "uxxxx"          # your KIT user name (not the password)
# mirror_dir = "~/ilias-mirror"   # optional override
```

The password is stored in the system keyring by `ilias_sync.py login`, which only you run, in your own terminal.

## Course table: `ilias-sync/courses/<semester>.toml`

Normally written by the agent with `ilias_sync.py add <course>`.

```toml
schema = 1
semester = "WS2026"

[[course]]
key          = "algo"                    # ^[a-z0-9_-]+$; used as mirror folder name and CLI argument
aliases      = ["Algo", "Algorithmen"]   # names you use when talking to the agent
local_folder = "Algo"                    # exact folder name under Courses/
complete_md  = "algo_complete.md"        # optional; default: the only *_complete.md in the folder
enabled      = true
mode         = "dry-run"                 # "dry-run" (report only) or "apply"
added        = 2026-10-01
# note_language = "Deutsch"              # optional; set by `ilias_sync.py language algo`; overrides the global note_language

  [[course.source]]
  title = "24500 – Algorithmen I"        # the title exactly as `discover` prints it
  dir   = "main"                         # ^[a-z0-9_-]+$; mirror sub-folder
  # default_category = "Uebung"          # optional: "Vorlesung" | "Uebung"
  # Optional regexes on the path below the source, case-insensitive:
  # uebung_patterns    = ['^Material/Woche \d+/Aufgaben/']
  # vorlesung_patterns = []
  # ignore_patterns    = ['(^|/)Abgabe']  # added to the global ignore_patterns

# Optional: a non-standard local layout
#   [course.dirs]
#   Vorlesung = "vorlesung"               # category → path inside the course (import target)
#   Uebung    = "uebung"
#   extra     = { tutor = "Uebung" }      # extra folder → category: only used to recognise local files
```

Validation (any violation → exit code 2 with the offending entry): unique `key`; at least one `source` per course, `(key, dir)` unique and `title` unique in the table; `local_folder` without `/`, `\`, `..` or a leading `.`; `mode` and `default_category` from the allowed values; `semester` equal to the file name and the target semester; all patterns compile; `note_language` a non-empty single-line string other than `course`; `dirs` keys from `Vorlesung`, `Uebung`, `Altklausur`, `extra` with relative paths.

A missing `local_folder` is not an error; that course only gets a report.

## Where files end up

```text
Courses/<course>/
  Vorlesung/              lecture PDFs (+ _md/ Markdown conversions)
  Uebung/Original/        exercise sheets and solutions
  Altklausur/Original/    old exams
  _neu/                   new files that could not be classified (sorted automatically where possible)
  <course>_complete.md    the consolidated note (written by the agent)
  Uebung/Aufgabe/, Altklausur/Aufgabe/   question banks (written by the agent)
```
