---
name: course-consolidate
description: Consolidate a university course's lecture slides, exercise sheets, old exams and existing notes into one topic-organised `<course>_complete.md` plus separate exercise and exam question banks, and keep them up to date incrementally when new material arrives (called by ilias-sync). For summarising material, LaTeX formulas and building question banks; it does not teach or grade.
---

# Course consolidation

Script messages follow `language` in this skill's `settings.toml` (`en` or `zh`).

## Note language and link style

Before writing anything for a course, run `python3 scripts/note_style.py <course dir>`. It prints `note_language` (the course's `note_language` in the ilias-sync course table, else the global `note_language` in `ilias-sync/settings.toml`) and `link_style`.

- Exit 3 means the global setting is `"course"` (write each course in its own language) and the course has no language yet: run `python3 <skills>/ilias-sync/scripts/ilias_sync.py language <key>`, which detects it from the lecture slides and writes it into the course table; tell the user the result (they can change it with `language <key> --set <language>`), then run `note_style.py` again. Unattended runs use the detected value and mention it in the change list.
- Write the note body, explanations and solution walkthroughs in `note_language`. In courses that mix languages, original task texts and official solutions stay in their original language and are not translated. Keep technical terms in the original language and give a translation in `note_language` the first time they appear (when the two differ).
- Fixed labels are written in `note_language` too: solution box titles, bank file titles, "Similar exercise", "Theory", "Practice", "Exam", "no official solution", "unofficial". The templates below show them in English.
- Changing a course's `note_language` later affects only new content. Rewriting an existing note in another language needs an explicit request from the user and goes through the full workflow.

**Note style** (the `style=` line of `note_style.py`): the vault's `.claude/skills/course-consolidate/note-style.md`, or `styles/detailed.md` when the vault has none (`styles/compact.md` is a shorter preset). The style decides only the layout: navigation, numbering, icons, folding, amount of detail, proofs, figures, tone. Write new content in that style, then do a layout pass over the changed sections and run the style's final checklist.

- A style never removes a base rule: content backed by the sources, source markers, the learning chain (Step 6), tasks and official solutions quoted in their original language, the split into exercise and exam banks, stable headings in incremental mode, never deleting user files.
- Changing the style affects only new content. Re-laying out an existing note in a new style needs an explicit request from the user; go chapter by chapter and show a pilot chapter first.
- **No style yet** (`note_style.py` prints `style_setup=needed`): in an interactive session, run the style interview below before writing the first note, even if the user didn't ask for it; one short sentence on why ("notes will follow your answers; takes a few minutes"). An unattended run writes in `styles/detailed.md` and adds "set up your note style" to the change list's "Needs your attention".
- **Setting up a style** (`style_setup=needed`, or the user says "set up my note style", "I want my notes to look like this", or gives a sample note): follow `references/style-interview.md`. It asks numbered rounds of questions (what the notes are for, a sample note, structure, depth, voice), starts from the closer preset, can copy the layout of a sample note, and always shows a pilot section in a temporary file (never in the note) before saving `note-style.md`. A sample that lacks parts of the learning chain only sets layout; the style still keeps the chain. Unattended runs never change the style.

`link_style` decides how links, images and collapsed blocks are written; never mix the two styles in one vault:

| | `obsidian` | `markdown` |
| --- | --- | --- |
| link to a heading | `[[Uebung/Aufgabe/03_Graphs#Blatt 03 · Aufgabe 2\|Übung Aufgabe 2]]` | `[Übung Aufgabe 2](Uebung/Aufgabe/03_Graphs.md#blatt-03--aufgabe-2)` |
| PDF page | `[[Vorlesung/VL03.pdf#page=4\|VL 03]]` | `[VL 03](Vorlesung/VL03.pdf#page=4)` |
| image | `![[file.png]]` | `![](_img/file.png)` |
| collapsed block | callout `> [!success]- Solution` | `<details><summary>Solution</summary>` … `</details>` |

Markdown style: paths are relative to the folder of the file that contains the link; write spaces as `%20` or put the path in `<…>`; anchors are GitHub slugs of the heading (lowercase, punctuation removed, spaces become `-`; a repeated heading gets `-1`, `-2` …). The examples in the steps below use the Obsidian form; translate them with this table.

## Responsibilities

The result is one course note organised by topic, plus separate question banks for exercises and for old exams. Everything must be usable for solving problems, and every explanation, example and exam hint must be backed by the course material.

- The notes are for learning, not a formula list. Every formula gets its **derivation idea**: 2–5 lines on where it comes from (e.g. "Simpson's rule integrates the parabola through three points instead of f"). Full formal proofs are written only when old exams ask for them, and folded.
- Formula and method topics follow the learning chain in Step 6; algorithm topics get the mechanism plus a trace.
- This is material maintenance: it never runs tests, grades or updates learning progress.

## Step 0: incremental mode (a `_complete.md` exists and material was added or updated)

Called automatically by `ilias-sync` after a sync, or when the user says "integrate <course>". Goal: change only what changed and keep headings and anchors stable, because other programs link to them.

**Where things go** (all under `Courses/<course>/`):
- lecture content goes into `<course>_complete.md`;
- exercises go by chapter into `Altklausur/Aufgabe/<NN_chapter>.md` or `Uebung/Aufgabe/<NN_chapter>.md` (tutorial and exercise-class tasks go into `Uebung/Aufgabe/`), reusing the course's existing chapter files;
- original PDFs stay in `Altklausur/Original/`, `Uebung/Original/` and `Vorlesung/`, placed there by `ilias-sync`; never move them;
- `_md/` and `_txt/` are intermediate files, not results.

1. **Find the files to process**: `python3 scripts/source_manifest.py status <course dir> --json` (add `--complete` for several `_complete.md` files, `--dirs` for a non-standard layout, same values as the ilias-sync course table). `new` + `changed` empty → say "nothing to integrate" and stop. Files in `_neu/` are not processed; remind the user to sort them.
2. **Convert to Markdown first**: `python3 scripts/pdf_to_md.py <course dir>`. **Always run it in its own systemd user unit**: `systemd-run --user --collect -p MemoryHigh=7G --unit=pdf2md-<course> --working-directory=$HOME -p StandardOutput=append:<log> python3 -u <absolute script path> <absolute course dir>`. MinerU needs 6–9 GB of RAM; run inside the agent's session it shares the session's cgroup, and under memory pressure systemd-oomd kills the whole session including subagents.
   - PDFs over 400 pages: exam-relevant ones (in Altklausur/Uebung/Tutorium folders, or named like lecture notes: Skript, VL, Folien, Lecture…) are converted in 100-page chunks (resumable, chunks in `_md/.<stem>.parts/`); reference books and manuals (Manual, Handbuch, Book…) and unclear cases are not converted and reported as `BIG`. Use `--force` on a single file if really needed.
   - When a PDF was updated, `--archive-dir <vault>/<archive_dir>` moves the old md and images to `<archive>/<course>/…/<stem>__<date>.md` before reconverting (ilias-sync passes it automatically).
   - Output: `_md/<stem>.md` next to each PDF, with `<!-- page N of M -->` markers. From now on **read `_md`**; fall back to `_txt` / pdftotext only for a PDF whose conversion failed (`FAIL`). Ignore a `(Handout)` version when the full version exists.
   - **Start integrating only when everything is converted**: `python3 scripts/pdf_to_md.py --dry-run <course dir>` must show `would convert 0`.
3. **Usefulness check (before writing anything)**: compare each new or changed file's `_md` with the note, the question banks and the archived old version, put it in one of four classes and write "file → class → reason" into the change list:
   - **duplicate** (already in the note or banks, or essentially the old version) → write nothing, only record it in the manifest;
   - **new exercise** (task or task type not in the banks) → question bank;
   - **new knowledge** (a topic the note lacks or that changed) → change only that section;
   - **irrelevant** (organisation, grades, submission pages…) → nothing.
   - New-term exercises that only change the numbers, and old exams whose task type is already in the bank: don't copy them in full; add one link line under the existing task, e.g. `Similar exercise SS2026: [[…/Blatt 03.pdf#page=2|Blatt 03 Aufgabe 2]]`. If the existing task lacks a solution or has an error, complete or correct it from the new material. Only new task types or new ways of asking are added in full.
   - **Old exams: collect only the 8 most recent.** Older exam tasks already in a bank stay; don't add more.
   - Courses with a lot of new material also go through this step; don't rewrite the whole course. Write a full chapter only if the note is missing that chapter.
4. **Updated lecture PDFs**: `python3 scripts/source_manifest.py find-old <course dir> <path>` finds the archived old version; `python3 scripts/pdf_page_diff.py <old> <new>` lists changed, added and removed pages. Read only those pages (plus context), find the affected sections and change only them. If the diff says it cannot compare, reread the new version. Changes to dates, page numbers or wording that don't affect content don't change the note.
5. **Subagents draft, the main session writes**: for changes across several chapters, give each chapter to a read-only subagent ("read `_md` → usefulness check → draft additions"). Subagents write drafts to a temporary folder and **never modify the vault**; the main session reviews every block, then writes, backs up and checks. With only a few files, do it yourself. Start subagents only after the course's `_md` is complete. Integrate one course at a time.
   - **Draft format**: blocks that `scripts/apply_drafts.py` understands (full description in its docstring): `@@ BANK: <path inside the course>` (omit for the main note) + `@@ UNDER: <heading line exactly as in the target file | END>` (optionally `@@ AFTER:` to disambiguate) + content + `@@@`; corrections use `@@ FIX` with fenced `OLD:` / `NEW:` (OLD must occur exactly once in the target). A complete new bank file is written separately and added with `--new draft=target`. Tell subagents the format and to append to the draft file after each part, so an interruption loses nothing.
   - **Writing**: `python3 scripts/apply_drafts.py <course dir> <drafts…> [--new …]` first as a dry run; when every target matches, add `--write --backup-dir <archive parent>/note-backups/<date>/<course>`. If any block doesn't match, nothing is written. Line endings of each file are kept; consecutive blocks with the same target keep their order.
   - **Checks after writing**: `python3 scripts/note_audit.py <vault> <course dir> --backup-dir <backup> [--files <new files…>]` checks the acceptance criteria 1, 4–7 (Step 8) on the changed sections, including links (`check_links.py`) and removed or renamed headings (`heading_diff.py`); fix every finding or say in the change list why it stays. Then the reader review for criteria 2 and 3 (Step 8). Commit only files with real changes (`git diff --ignore-cr-at-eol --name-only`).
6. **New lecture material** goes into the matching chapter, following the writing rules below.
7. **Exercises**: new-term exercise sheets, solutions and exams are added as **new tasks** to the matching bank with the term in the heading (e.g. "SS2026 · Blatt 03 · Aufgabe 2"); tasks from older terms are **kept**, never deleted or rewritten. If a solution already contains the task text, take the task from it.
8. **Exercise-class and tutorial slides**: examples and tasks → question bank (heading with source and term); explanations and walkthroughs → a collapsed callout `> [!example]- Tutorial 05: <topic>` in the matching note section. Don't copy what the lecture already says.
9. **Source markers**: every changed or new paragraph (including new bank tasks) ends with an invisible comment `<!-- src: <path inside the course>.pdf p.<page> -->` (`p.12-14` for ranges, `;` between sources); supplements that are not from the lecture use `<!-- src: supplement -->`. Don't add markers to old content.
10. **Finish**: if `heading_diff` reports 🔴 removed or possibly renamed headings, list them in the change list and **tell the user before anything is published**; wait for confirmation (other programs link to headings). Then record with `source_manifest.py record --files <integrated files…> --sections <section headings…> --mode incremental`; resolve removed or renamed sources with `resolve` after the user confirmed. Run `status` again: nothing should be pending.
11. **Change list**: write `<changes_dir>/<YYYY-MM-DD>_<course folder>.md` listing changed or new sections (exact heading text), new tasks (bank file + heading) and the material and pages each is based on. It is not written into `_complete.md`.
12. If more than half of the course material changed, or the manifest is missing and the user doesn't accept a baseline, fall back to the full workflow below and say why.

## Step 1: inventory and verify the material

List the course folder (`rg --files`) and separate lectures (Vorlesung), exercises (Übung), old exams (Altklausur), solutions (Lösung, exercise-class slides) and existing Markdown.

- Read the lectures in scope completely; a full consolidation covers all lectures. Don't trust an existing `_complete.md` blindly.
- Check formulas of existing notes against the PDF.
- Read old exams one by one to find what is actually examined: definitions, formulas, results, worked examples and exam hints.
- Without separate old exams, look for tasks marked `Alte Klausuraufgabe` in exercise sheets; they count as exam tasks. If there are no confirmed exam tasks, say so; don't pass off lecture self-tests as exam tasks.
- Course-wide exam advice (e.g. "Hinweise zur Klausur") goes after the overview, before the first chapter.

## Step 2: extract text and solutions

Use `scripts/pdf_to_md.py` (MinerU, formulas as LaTeX, tables kept) as described in Step 0. Fallback for PDFs whose conversion failed: `scripts/extract_pdf.py` (needs pypdf), which writes `_txt/` next to the PDFs. Check figures, scans, handwriting and doubtful formulas against the PDF page.

Decide the role of a document by its content and task numbers, not only its file name:

| Material | Use |
| --- | --- |
| Lösung / Musterlösung | quote the official answer faithfully in the bank, keeping numbers and notation |
| Exercise-class slides | mechanism explanations, step-by-step examples, walkthroughs; can also be an official solution source |
| Both | structure by the class explanation, align with the written solution; list and check conflicts instead of silently merging |

## Step 3: scope

Use choices the user already made; ask only about gaps that change the result. Defaults:

- Merge theory, typical examples and exam relevance by topic, not as three summaries by source.
- Every computable formula gets an example with real numbers computed to the end; piecewise formulas cover every branch.
- Every chapter has one combined example from an exercise or exam; long ones go to the bank and are linked.
- The note says how exams ask a topic, common mistakes, and links to the bank; full tasks and solutions live in the bank.
- Back up `_complete.md` before overwriting; never replace a whole course note with a single-chapter draft.

## Step 4: formulas and accuracy

All maths in LaTeX (`$…$` inline, `$$…$$` blocks). Before each formula say what it is for; explain symbols the first time they appear. Conditions, cases, units and example numbers must match the source; don't just re-typeset a wrong old formula.

## Step 5: language and terms

Repair umlauts lost in extraction (Häufigkeit, Größe, Übung…). Language rules: see "Note language and link style" above. Short sentences, one idea each.

## Step 5.5: figures

Add a figure only if (1) an exam or exercise task requires reading a figure (a given topology, structure or values), or (2) the topic is a core mechanism whose structure text cannot convey (circuit, protocol state machine, data-structure changes, ER diagram). Decorative and background figures are skipped even if the slides have them.

| Content | Form |
| --- | --- |
| message exchange, time-sequence diagrams | Mermaid `sequenceDiagram` |
| protocol state machines | `stateDiagram-v2`, states and conditions as in the original |
| trees, graphs, lists | `graph TD` / `graph LR` |
| dynamic processes (pointer changes, sorting, traversal) | 2–4 key frames, one sentence each |
| field and bit layouts | tables |
| complex topologies, grids, hand drawings that can't be redrawn exactly | crop of the original PDF page |

Check every redrawn figure against the rendered PDF page. Final exercise images go to `Uebung/Aufgabe/_img/`; reference them with `![[file.png]]`.

## Step 6: write the main note

**Before introducing a new concept**, read the preceding passage as a beginner. What question can the reader now ask that the new concept answers? If the connection is already clear, proceed. If it depends on an unexplained idea, bring its existing explanation forward or add the smallest example that makes the connection clear. For instance, after partial derivatives, “What if I move in a direction other than a coordinate axis?” motivates the directional derivative. Follow the supplement rule below for material added beyond the slides.

**引入新概念前**，先站在初学者的角度读一遍前文。读到这里，学生自然会问什么，而新概念恰好能回答它？如果衔接已经清楚，直接往下写。如果中间还差一个没讲明白的概念，就把已有的解释提前，或补一个足以打通思路的小例子。比如讲完偏导数，学生可能会问：“如果我沿着坐标轴以外的方向走，函数的变化率怎么算？”这时就有了引出方向导数的理由。超出讲义的补充内容按下方规则标注。

Start with an overview and a chapter map, then write each topic with the structure that fits:

| Type | Required content |
| --- | --- |
| Formula / method | the learning chain below |
| Algorithm / data structure | intuition and problem solved → step-by-step mechanism and invariants → the lecture's pseudocode with line comments → trace or figure → complexity and exam hints |
| Definition | purpose, exact definition, needed terms; no forced numeric example |

**Learning chain** (required for every named formula or method, in this order; no style may drop a step, a compact style only shortens each step):
1. the problem it solves;
2. intuition or a geometric picture;
3. derivation idea (2–5 lines; the full proof only if exams ask, folded);
4. the formula, each symbol explained on first use;
5. when to use it and its prerequisites;
6. a complete worked example with real numbers, then a sanity check;
7. common mistakes.

- **Reference sections**: `references/examples/formula.md` (formula or method), `theorem.md` and `algorithm.md` show the depth the learning chain must reach. Read the one that matches before writing a topic of that type; take the depth from them, the layout from the vault's own note style.
- **Families of methods** (e.g. rectangle, midpoint, trapezoid and Simpson's rule): give each method its own subsection with the full chain, then close with a comparison table (accuracy/order, cost, when to use). The table comes after the individual explanations and never replaces them.
- **Thin lecture material**: when the slides only state a formula, add the standard textbook explanation (derivation idea, picture), labelled in `note_language` as a supplement that is not from the lecture (e.g. "Supplement (not in the lecture)") and marked `<!-- src: supplement -->`. Use the lecture's notation and never contradict its results. Don't search the web for it.
- Examples are computed step by step to the end; every branch shown.
- Each topic gets at most two practice links, each to an exact task (see Step 6.5). If there's no real task, say so; never invent task numbers or empty anchors.
- Before overwriting, keep a backup `<course>_complete.backup.md` (timestamped if the name exists).

## Step 6.5: question banks (exercises and exams separately)

Classify tasks by purpose, not by which PDF they happen to be in: exercise sheets are practice; Altklausur holds only confirmed exam tasks (including `Alte Klausuraufgabe` inside exercise sheets), with the term marked as unknown if unclear. A task spanning topics is filed once under its main topic and linked from the others. Bank files are numbered like the note's chapters.

```text
Courses/<course>/
  Vorlesung/                    lecture PDFs with _md/, _txt/
  Uebung/
    Original/                   original PDFs with _md/, _txt/
    Aufgabe/
      NN_Topic.md
      _img/
  Altklausur/
    Original/
    Aufgabe/
      NN_Topic.md
```

Template for an exam bank file:

```markdown
# NN Topic · old exam tasks
> Theory: [[course_complete#N. Topic]]

## <term> · Aufgabe N (M points)

### Aufgabe
<task text, or cropped images of the original>

> 📖 Theory → [[course_complete#N. Topic]]

> [!success]- Solution
> <official solution, quoted faithfully>
```

The same file with `link_style = "markdown"` (paths relative to `Altklausur/Aufgabe/`; leave an empty line after `<summary>` and before `</details>` so Markdown inside is rendered):

```markdown
# NN Topic · old exam tasks
Theory: [N. Topic](../../course_complete.md#n-topic)

## <term> · Aufgabe N (M points)

### Aufgabe
<task text, or cropped images of the original>

📖 Theory → [N. Topic](../../course_complete.md#n-topic)

<details><summary>Solution</summary>

<official solution, quoted faithfully>

</details>
```

- Solutions come from the official Lösung or class explanation and are quoted faithfully. Without an official solution write "no official solution"; a hint you derived yourself must be labelled as unofficial.
- Solutions are collapsed: Obsidian style in `[!success]-` callouts where every line, including empty ones, starts with `>`; Markdown style in `<details>`.

Practice links in the note, at most two per topic, each to an exact task:

```markdown
> 🧪 Practice → [[Uebung/Aufgabe/NN_Topic#Blatt 03 · Aufgabe 2|Übung Aufgabe 2]]
> 📝 Exam → [[Altklausur/Aufgabe/NN_Topic#2021 · Aufgabe 2|Exam Aufgabe 2]]
```

## Step 7: pilot, then batches

For a large course, first finish one representative topic completely (content, sources, bank links) and show it; agree on open format choices, then continue chapter by chapter. Don't overwrite the full note with single-chapter drafts.

## Step 8: final check and delivery

**Acceptance criteria** (all must hold before a consolidation counts as done; incremental runs check the changed sections only):
1. Every display formula has a sentence before it saying what it computes.
2. Every named formula or method has the learning chain of Step 6 (intuition, derivation idea, prerequisites, worked example with numbers).
3. Every family of methods is explained one by one, then compared in a table.
4. At most 3 display formulas in a row without text between them.
5. Each topic has at most 2 practice links, each to a specific task.
6. New content has source markers; supplements are labelled and marked `<!-- src: supplement -->`.
7. Links resolve and no heading was removed or renamed.

`scripts/note_audit.py` checks 1 and 4–7 (`--all` for a full consolidation). Criteria 2 and 3 need reading: a **cold-read review** following `references/cold-read.md`. Give each changed section (each chapter for a full consolidation) with that file to a read-only subagent that knows only the prerequisites and earlier chapters and does not see the slides; it lists, as `original sentence → improved sentence`, every place where such a reader gets stuck and every missing or unclear step of the learning chain. The main session fixes what it reports, changing only the named sentences.

1. Check coverage of the material, sources of formulas and examples, and the classification of both banks; mark gaps explicitly.
2. List figures that are required by Step 5.5 but missing (section, what is missing, why).
3. Run `scripts/note_audit.py <vault> <course dir> --all` and the reader review above; check every link target, heading anchor and image reference in the note and both banks (not just a sample).
4. Back up, then update the final note; report topics, material read, number of tasks and open items.
5. Delete only this run's temporary files and merged drafts; never delete the user's files.
