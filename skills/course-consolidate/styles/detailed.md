# Note style: detailed study notes

The default style. It decides how notes look: navigation, numbering, icons, folding, tone. It never decides what goes in: the base rules in SKILL.md (sources, learning chain, exact task quotes, stable headings) always apply, and no line here overrides them.

Copy this file to `<vault>/.claude/skills/course-consolidate/note-style.md` and edit it to change the style; or ask the agent to set up a note style. Collapsed blocks are written according to `link_style` (Obsidian callouts `> [!note]- Title` or `<details><summary>Title</summary>`); below they are called "fold".

## Navigation

- Before the first chapter there is exactly one course overview: the course's main question, a main line of at most 9 nodes, and this table:

  | Chapter | Core question | Prerequisites | What it produces | Used later for | Exam role |
  | --- | --- | --- | --- | --- | --- |

- Every teaching chapter (`##`) starts with a visible "chapter coordinate", and every teaching section (`###`) with one line `📍 Section coordinate: …`. A coordinate answers course → chapter → section → current question → later use: why learn this now and what it enables. Coordinates are not numbered, not folded, and don't repeat definitions or formulas. Table of contents, exam notes, appendices and pure indexes need none.
- The overview does not copy the table of contents. Parallel tools are called parallel; never invent a causal chain. Unknown dependencies or exam roles are marked "to be confirmed".

## Numbering and icons

- Bold main-line headings get ①②③ only when there really is a teaching order; numbering restarts in every `###`/`####`. Single blocks, meta information (source, exam relevance) and items inside lists get no circled numbers. Steps inside a paragraph use `1. 2. 3.`.
- Icons mark the kind of block:

  | Icon | Kind |
  | --- | --- |
  | ❓ | what it is, what it solves |
  | 📖 | definition, concept, notation |
  | 📐 | formal problem |
  | ⏱️ | time and space complexity |
  | 🔗 | recap, connection |
  | 🧮 | proof |
  | 💡 | result, theorem, key point |
  | 🎯 | method, algorithm steps, pseudocode |
  | 🎬 | step-by-step animation |
  | 🔢 | example (takes no main-line number) |
  | 🔤 | first appearance of a term |

- Keep one legend of the icons after the overview.
- Headings hold only number, icon, name and key terms; exam tags go at the end of the line. Connections to the previous or next item are written as visible text below the heading, not in brackets inside it.
- **Parallel groups** (N kinds, N methods): first an overview table or list of all items (# / name / one-line purpose), then each item marked `(n/N)`. `(n/N)` marks a position in a classification; circled numbers mark teaching order; don't mix them.

## Folding

| Content | Fold when | Shown as |
| --- | --- | --- |
| proof | a real multi-step argument; a one-line proof stays visible | visible anchor + fold "Proof" |
| pseudocode | more than about 5 lines | visible anchor + fold "Code" |
| animation | two or more frames | visible anchor + fold "Animation" |
| example | always (numbers or a concrete scenario) | unnumbered anchor `→ 🔢 Example (topic):` + fold "Example" |
| term explanation | can be skipped without losing the thread | visible anchor + fold "Explanation" |
| reference index | exam topic tables, repeated formula or term tables | fold with the original title |

- The anchor tells the reader what is inside; the fold only hides the details. Fold titles are the short words above, without numbers, icons or "click to open".
- Content the main line needs in order to be understood is never folded (examples and proofs are folded by this style, which is fine because their anchor stays visible).
- A section that is pure background, not examined and not needed later, may be folded completely as "Background (short reason)"; its heading, coordinate and the one or two results needed later stay visible. "Unknown whether examined" is not "not examined".
- In Obsidian callouts every line, including empty ones, starts with `>`; tables inside have an empty `>` line before and after.

## Detail and examples

- Every computable formula gets an example with real numbers, computed to the end; piecewise formulas get one per branch.
- Every chapter has one combined example from an exercise or exam; long ones live in the bank and are linked.
- Each topic links at most two practice tasks, each to an exact task.

## Proofs

- Full proofs only when exams ask for them, folded (the derivation idea is a base rule and always visible).
- If exams don't require a proof, say "proof not required, only its use".

## Figures

- Only when a task needs reading a figure, or for a core mechanism whose structure text cannot convey (see SKILL.md Step 5.5). Decorative figures are skipped.
- Mermaid `sequenceDiagram`: one interaction per line, every operation a full arrow statement (never `T2->>DB: Write(A); commit`).

## Tone

- Plain, precise sentences in `note_language`; no forced slang, slogans or metaphors. A metaphor only when it gives a new intuition.
- A paragraph that contains two or more different things, steps or turns becomes one lead sentence plus numbered short sentences.
- Terms, symbols and abbreviations a reader may not know get a reading or full name and a short meaning in `note_language` on first use, also inside folds.
- Between neighbouring items, say what the previous step solved, what is left, and why the next step follows; this connection is visible text, never only inside a fold.

## Final checklist (after a layout pass)

| Check | What to look at |
| --- | --- |
| navigation | one overview; coordinates visible; with all folds closed the main line still reads |
| numbering | circled numbers only on main-line steps; none on examples or inside paragraphs |
| headings | no long connections in brackets; exam tags at line end; links to changed headings updated |
| folding | inline "e.g." examples, exam topic tables, background parts folded per the table; nothing the main line needs hidden |
| parallel groups | overview plus `(n/N)` complete |
| long paragraphs | paragraphs over about 200 characters checked against the splitting rule |
| terms | first appearance of every unfamiliar term explained |
| rendering | fold syntax, table blank lines, Mermaid statements, formula delimiters |
