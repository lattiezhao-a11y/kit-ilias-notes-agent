# Note style interview

How to find out what notes a user wants before writing the first note for them, and turn the answers into `note-style.md`. Used when `note_style.py` prints `style_setup=needed` in an interactive session, or when the user asks to set up or change their note style.

## How to ask

- Ask in the user's language, in plain text, in rounds of three or four numbered questions. The user answers by number ("1 A, 2 C, 3: …").
- Every question offers lettered options and says which one you recommend and why in one sentence. "Other" is always allowed.
- Where an option is hard to picture, show a three-to-five-line sample of it (taken from `styles/detailed.md`, `styles/compact.md` or `references/examples/`).
- If an answer contradicts an earlier one or a base rule, say so and ask again; don't silently pick one.
- Base rules are not up for choice: the learning chain, source markers, quoting tasks in their original language, never deleting files. If the user asks to drop one (for example "no examples"), explain what the rule protects and offer the closest style option (for example "examples folded" or "one short example").

## Questions

Round 1: what the notes are for

1. **When do you use the notes?** A: learning the material during the semester (start from `detailed`). B: revising before the exam (start from `compact`). C: both: detailed text, but a short summary at the end of each chapter.
2. **Do you have a note you like?** Your own notes, a book chapter, a friend's summary, a screenshot. If yes, read it and copy its layout (not its content) into the style file; skip the questions it already answers.
3. **Which course should the pilot use?** Recommend the course with the hardest formulas, because that is where a style shows whether it helps.

Round 2: structure

4. **Navigation.** A: one course overview table at the top plus a short "why this section now" line at every section (detailed). B: a short list of chapters, one line each (compact). C: no overview.
5. **Numbering and icons.** A: icons for the kind of block (definition, theorem, example, method …) and ①②③ for teaching steps. B: only two icons, 💡 result and ⚠️ exam-relevant. C: plain headings, no icons.
6. **What gets folded?** Multiple choice: examples, proofs, pseudocode, long explanations of terms, background not needed for the exam, nothing. Remind the user that content the main line needs is never folded.

Round 3: depth

7. **Examples.** A: one worked example per formula, every case of a piecewise formula, plus one exam-style example per chapter. B: the shortest example that shows every step. C: A, and a second example where the method fails or needs care.
8. **Proofs.** A: full proofs only where exams ask for them, folded. B: never full proofs, only the derivation idea (always there). C: every proof from the lecture, folded.
9. **Practice links per topic.** A: two exact tasks. B: one. C: none in the note, only in the question bank.
10. **Figures.** A: only where text cannot show the structure (a mechanism, a state diagram, a figure a task needs). B: only when a task cannot be solved without it. C: as many as help, including Mermaid diagrams.

Round 4: voice

11. **Tone.** A: plain, precise sentences. B: conversational, with analogies when they give a new intuition. C: keyword style, as short as possible (still full sentences for the learning chain).
12. **Terms.** A: original term in brackets on first use (e.g. "conjugate gradients (cg-Verfahren)"). B: original term everywhere. C: only your language.
13. **Anything you can't stand in notes?** Free text, e.g. "long paragraphs", "emoji", "English terms". Each answer becomes a line in the style's final checklist.

## After the answers

1. Copy the closer preset (`styles/detailed.md` or `styles/compact.md`) and change only the sections the answers change. Keep the section headings (Navigation, Numbering and icons, Folding, Detail and examples, Proofs, Figures, Tone, Final checklist).
2. Pilot: lay out one representative section of the pilot course in the new style in a temporary file (never in the note itself) and show it.
3. Ask what to change; adjust the style file and the pilot until the user says it fits. Two or three rounds are normal.
4. Save as `<vault>/.claude/skills/course-consolidate/note-style.md` (and the same path under `.agents/` if the vault has it). Tell the user that existing notes stay as they are and that they can re-run this interview at any time.
