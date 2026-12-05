<!-- Reference section (theorem type): the depth and way of explaining the learning chain should reach. From a real course note (Theoretische Grundlagen der Informatik, 2.1), translated. Layout comes from the style file; the content depth comes from here. -->

### 2.1 Pumping lemma for regular languages (Pumping-Lemma für reguläre Sprachen)

**What it is for:** proving that a language is **not** regular. It is a necessary condition, not a sufficient one: a language that satisfies the pumping lemma need not be regular, but one that violates it is certainly not regular.

**Statement:**
If $L$ is regular, there is a constant $n\in\mathbb{N}$ (the pumping length) such that every $w\in L$ with $|w|\ge n$ can be split as $w=uvx$ with

$$|uv|\le n,\quad v\neq\varepsilon,\quad \forall i\in\mathbb{N}_0: uv^ix\in L$$

(Intuition for $n$: the number of states of a DFA, whose state set $Q$ is finite (section 1.4). A word longer than the number of states must pass through a loop in the automaton, and that loop can be "pumped" any number of times.)

<details><summary>In plain words</summary>

If the word is long enough (longer than the number of states), the automaton must have gone round a loop. You may go round that loop as often as you like and the word must stay in the language. If you find one number of rounds that breaks the language, the language is not regular.

</details>

**Standard proof pattern for "not regular":**
1. Assume $L$ is regular, with pumping length $n$.
2. **Choose one particular word** $w\in L$ with $|w|\ge n$ (you need one, not all; a good choice decides the proof).
3. The opponent picks any split $w=uvx$ with $|uv|\le n$, $v\neq\varepsilon$.
4. You find an $i$ with $uv^ix\notin L$: contradiction.

<details><summary>Classic example: $L=\{a^kb^k\mid k\ge 0\}$ is not regular</summary>

1. Assume it is regular, with pumping length $n$.
2. Choose $w=a^nb^n$; clearly $|w|=2n\ge n$.
3. Any split $w=uvx$ with $|uv|\le n$. **Why $uv$ lies entirely in the $a$ part:** the first $n$ letters of $w=a^nb^n$ are all `a` (the first `b` is at position $n+1$), and $|uv|\le n$ means $uv$ consists of at most the first $n$ letters. So $uv$ contains no `b`, and $v$, a non-empty piece of $uv$, is $v=a^j$ with $j>0$ (since $v\neq\varepsilon$).
4. Take $i=2$: $uv^2x=a^{n+j}b^n\notin L$ (more $a$ than $b$): contradiction.

⚠️ $|uv|\le n$ is the key restriction: it pins $v$ to the first $n$ letters and limits the opponent's choice. Without it the opponent could let $v$ cross the border between $a$ and $b$, and pumping would not give a contradiction.

</details>

<details><summary>Exam example: two similar languages, one regular and one not</summary>

$$L_1=\{w\in\{0,1\}^*\mid|w|_1-|w|_0=1\}\qquad L_2=\{w\in\{0,1\}^*\mid|w|_1-|w|_0\equiv1\pmod2\}$$

($|w|_i$ is the number of occurrences of symbol $i$ in $w$.) $L_1$ requires exactly one more 1 than 0s (not regular, full proof in the exam bank); $L_2$ only requires the difference to be odd (regular: switch between two states on every letter). **For the same kind of "count difference" language, an exact value makes it non-regular, a parity keeps it regular.** This is how exams test whether to use the pumping lemma or to draw an automaton.

</details>

🧪 Practice → [Pumping lemma exercises](Uebung/Aufgabe/02_Pumping_Nerode.md#pumping-lemma-anwenden)
📝 Exam → [14557: regular or not?](Altklausur/Aufgabe/02_Pumping_Nerode.md#14557--problem--pumping-lemma-regulär-oder-nicht)

**Intuition: what makes a language non-regular?** (exercise class 01)
- Every finite language is regular, so every non-regular language is infinite.
- "Finite automata cannot count" is a common saying, but they can count up to a **fixed constant**: $\{w\in\{a,b\}^*\mid w\text{ contains 42 }a\text{ and 17 }b\}$ is regular, $\{a^nb^n\}$ is not. So "it has to count" is **not a proof**; use the pumping lemma or Nerode.
- Practice your intuition: contains the substring $010$ ✔ regular; as many 0s as 1s ✘; even binary numbers $(0\cup1)^*0$ ✔; fourth letter from the end is 0 ✔ $(0\cup1)^*0(0\cup1)^3$; the **middle** letter is 0 ✘; $|w|_1\bmod3=0$ ✔ $(0^*10^*10^*10^*)^*\cup0^+$.
- The pumping lemma only gives a **necessary** condition: satisfying it does not imply regular (the exercise sheets have a language that satisfies it but is not regular).

<!-- src: Uebung/Original/_md/Uebung_01.md p.29-30 -->
