# Cold-read review

The reader review for acceptance criteria 2 and 3 (SKILL.md Step 8). A read-only subagent reads one section of a note the way a student would who knows only the prerequisites and the earlier chapters of this course. It does **not** read the lecture slides, the tasks or the solutions. One place where such a reader gets stuck is enough to send the section back.

## How to run it

1. Give the subagent the section text (from its heading to the next heading of the same level), the note's chapter list, and this file. Nothing else.
2. It reads paragraph by paragraph and asks every question under "Ask at every paragraph".
3. It also checks the learning chain: for every named formula or method, which of the seven steps (problem, intuition, derivation idea, formula with symbols, when to use, worked example, common mistakes) is missing or cannot be understood; and every family of methods that is compared without being explained one by one.
4. Every finding is written as `original sentence → improved sentence`; a reordering names the paragraph order. Fixes replace only the named sentences or paragraphs and leave the rest alone.
5. Before adding an explanation, check whether rewriting or deleting is enough. Conditions go into one short premise sentence, not into a longer text.
6. After the cold read, the usual correctness check against the sources follows.

Also look for these, which come up again and again: one sentence carrying three things; convoluted sentences; made-up terms; unclear pronouns; one word meaning different things in neighbouring sentences; a main-line step given only in abstract words without numbers; a term used before it is explained (the first time a technical term appears, give it in the course language and in the note language); wrong section names in cross-references; one thing called by different names; two figures for the same point; a figure placed before the text it explains; rules stated too broadly (missing a premise or an exception); content needed to follow the main line hidden in a fold.

## Ask at every paragraph

1. **Was this word or symbol explained before?** If not, explain it first, with an example.
2. **Why is this here now?** If its relation to the section's question cannot be said, move it to a supplement or delete it.
3. **Did a symbol change its meaning?** Most often a value at one point becomes a function of all points (a number $\partial_xf(1,2)=4$ followed by the function $\partial_xf=2xy$), "one" becomes "a family", or "an example" becomes "the general case". Say so and plug in a few values.
4. **Does the metaphor add a detour?** If you can say "the $x$ direction", don't say "eastwards". Use a metaphor only when it brings a new intuition.
5. **What will the reader ask after this paragraph?** Write the question down and check that the next one or two paragraphs answer it; otherwise answer it or say "answered in section …".
6. **Did the example quietly turn into the general case?** When moving from a concrete function or interval to a general $f$ or $[a,b]$, say in one sentence that the same holds for any $f$ of that kind, and what the new letters are.
7. **Does one letter mean two things in this section?** One letter, one meaning per section. A frequent case: $x, y$ first as coordinates of $f(x,y)$, later as points of $\mathbb R^m$. Either say "from here on $x$ is a point of $\mathbb R^m$" and try one point, or rename the point to $p$, $q$. After writing a section, list every letter with what it stands for; if one letter has two lines, rename one.
8. **Does every word and claim in a summary or rule of thumb appear in the text?** Statements like "the larger …, the larger …", "every time" or "only" are checked with two concrete values first. When an example illustrates a condition, make sure the example really satisfies it.
9. **Is a theorem just dropped in?** First show what goes wrong without its conditions, then why they suffice (one or two sentences of reason, or a worked example), and only then give it a name. If exams don't require the proof, say "proof not required, only its use".
10. **Can the main line be said in one sentence after reading?** Write down the section's main-line sentence. If you can't, or the text doesn't say how its pieces relate, send it back with a proposed main-line sentence.
11. **What can be deleted?** List sentences, figures or paragraphs that repeat, don't serve the main line, or have a shorter reason. If deleting a paragraph does not hurt the main line, send it back.

## Frequent trouble spots

A value at one point versus the whole function: $f'(x_0)$ and $f'$, $Df(x_0)$ and $Df$, $\nabla f(x_0)$ and $\nabla f$, the integral function $F(x)=\int_a^xf$, Riemann sums $S_n$ and $S(f,Z)$.
