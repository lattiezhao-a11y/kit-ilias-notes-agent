Weekly automation, stage 2: integrate this week's new ILIAS material into the course notes and question banks. You run unattended and **cannot ask the user anything**. Everything that needs a decision from the user goes into the "Needs your attention" section of the weekly summary; then carry on with the next course.

The working directory is the vault root. The skills live in `.claude/skills/` (Claude Code) or `.agents/skills/` (Codex, same content), written `<skills>` below. First read `<skills>/ilias-sync/SKILL.md` and Step 0 of `<skills>/course-consolidate/SKILL.md` and follow their rules; this prompt only adds what is different when nobody is watching. Paths such as `<changes_dir>` and `<archive_dir>` come from `.claude/skills/ilias-sync/settings.toml` `[paths]`.

1. **Check**: `python3 <skills>/ilias-sync/scripts/weekly.py ready` (waits for the background PDF → Markdown conversion, up to 6 hours).
   - Exit code 2: this week's sync didn't run. Don't integrate; go to step 4 and write the reason and the report path into the summary.
   - Lines `READY <course> new=N changed=M …`: integrate the courses with N+M > 0. `PENDING` courses are skipped this week (no integration before `_md` is complete); mention them in the summary.
   - `CONFIRM <course> key=<key>` lines: courses held back by the bulk update guard (a new edition would replace many files). Only these need the user; list them with the command `sync <key> --confirm-bulk-update <key>`. A "new edition detected" note in a report *without* a `CONFIRM` line is informational: the new term's files are arriving week by week and were imported normally.
   - Read the sync reports named on the `REPORT` lines (the `.md` with the same name): note files left in `_neu` and errors.
2. **Integrate course by course** (one at a time, in alphabetical order of the course folder): handle the new and changed files listed by `source_manifest.py status`, following course-consolidate Step 0.
   - First run course-consolidate `note_style.py <course dir>` for the note language and link style. Exit 3: run `ilias_sync.py language <key>`, use the detected language and list it under "Needs your attention" so the user can change it; if it cannot be detected, skip the course and list it there.
   - Do the usefulness check before writing. Collect only tasks from the 8 most recent exams; keep old tasks that are already in the banks.
   - For a lot of material, give chapters to read-only subagents that write drafts in the `apply_drafts.py` format to a temporary folder. Review them, then write with `apply_drafts.py --write --backup-dir <archive parent>/note-backups/<date>/<course>`.
   - After writing, run `heading_diff.py` on every changed file, then `check_links.py`.
   - **If heading_diff reports removed or possibly renamed headings**: don't commit this course. Restore its changed files from the backup, copy the drafts to `<changes_dir>/pending/<date>_<course>/`, add it to "Needs your attention" and continue with the next course.
   - Fix broken links you can fix; list the others in the change list.
   - Write the change list `<changes_dir>/<date>_<course>.md` and record the integrated files with `source_manifest.py record`.
   - `git add` only the files of this course with real changes (`git diff --ignore-cr-at-eol --name-only -- Courses/<course>`) plus the change list, commit them as one commit, then `git push`.
3. **Rules**:
   - Never delete user files; back up notes before changing them.
   - Never run MinerU inside this session (only through weekly.py / pdf_to_md in their own systemd unit).
   - Don't touch uncommitted changes that have nothing to do with this integration.
   - Don't modify files of other repositories or programs.
4. **Weekly summary**: run `python3 <skills>/ilias-sync/scripts/weekly_summary.py` to write `<changes_dir>/latest.md`, then append a section "## Needs your attention" listing:
   - failed or skipped syncs and courses;
   - files left in `_neu`;
   - courses from the `CONFIRM` lines, with the command to run;
   - huge reference PDFs that were not converted (`BIG`);
   - courses not committed because headings were removed or renamed;
   - doubtful entries without an official solution.

   Write "Nothing" if there is nothing. Commit `latest.md` and push.
5. Finish with three to five lines of text: which courses were integrated, how many changes each, and what needs the user's attention.
