<!-- Reference section (algorithm type): the depth and way of explaining the learning chain should reach. From a real course note (Algorithmen I, 4.1), translated. Layout (icons, folds, coordinates) comes from the style file; the content depth comes from here. -->

### 4.1 Insertion Sort ($O(n^2)$, stable)

**What it is / what it solves:** the simplest sorting method, like sorting a hand of cards: the left hand holds the sorted cards, and each new card is pushed into its place among them. On small or almost sorted inputs it is actually the fastest, which is why Quicksort hands small segments to it.

**How it works:**
1. **Invariant:** the first $i-1$ elements are sorted.
2. **Inserting:** take element $e=a[i]$, walk left from it, shift every element larger than $e$ one place to the right, and put $e$ into the gap.
3. **Sentinel:** $a[1]$ serves as a sentinel, so the inner loop needs no bounds check.

**Pseudocode**

<details><summary>Code</summary>

```
Procedure insertionSort(a: Array[1..n] of Element)
  for i := 2 to n do
    invariant a[1] ≤ ··· ≤ a[i−1]            // the first i-1 are sorted
    e := a[i]                                 // the element to insert
    if e < a[1] then                          // smaller than everything: shift all, put it first
      for j := i downto 2 do a[j] := a[j−1]
      a[1] := e
    else                                      // otherwise a[1] is the sentinel; walk left to the gap
      for (j := i; a[j−1] > e; j−−) a[j] := a[j−1]
      a[j] := e
```

</details>

**Trace** ($[4,7,1,9]$; left of `|` is the sorted part)

<details><summary>Steps</summary>

1. ⟨4⟩ | ⟨7,1,9⟩: take 7, larger than 4, stays.
2. ⟨4,7⟩ | ⟨1,9⟩: take 1, moves to the front.
3. ⟨1,4,7⟩ | ⟨9⟩: take 9, largest, stays.
4. ⟨1,4,7,9⟩: done.

</details>

**Complexity and exam hints:** worst case (reversed input) every element walks to the front, $\Theta(n^2)$; best case (sorted input) $O(1)$ per element, $\Theta(n)$. Stable, in-place. Typical question: why Quicksort switches to it for small segments.

<details><summary>Exercise class 04: average case of insertion sort = number of inversions</summary>

1. **Swap version:** `while (j>0) & (A[j−1] > A[j]) swap(A[j−1], A[j]); j−−`. Worst case (reversed input): $\frac{n(n-1)}{2}=\Theta(n^2)$ comparisons and swaps.
2. **Inversion:** an index pair $(i,j)$ with $i<j$ and $\sigma(i)>\sigma(j)$. A permutation has between $0$ (sorted) and $\binom n2$ (reversed) inversions.
3. **Key observation:** swapping two adjacent elements in the wrong order removes **exactly one** inversion, so the number of swaps equals the number of inversions $X(\sigma)$ of the input.
4. **Expectation:** for a uniformly random permutation of distinct elements, let $X_{i,j}=1$ exactly when $(i,j)$ is an inversion, so $X=\sum_{i<j}X_{i,j}$. By linearity of expectation

$$
E(X)=\sum_{i<j}E(X_{i,j})=\binom n2\cdot\frac12=\frac{n(n-1)}{4},
$$

   so the average case is also $\Theta(n^2)$, only half the constant of the worst case.
5. **Compared with selection sort:** selection sort always makes $\frac{n(n-1)}{2}$ comparisons. On an almost sorted input (few inversions) insertion sort is $O(n)$, selection sort still $\Theta(n^2)$.
6. **Sentinel:** setting $A[-1]:=-\infty$ removes the test $j>0$ (the lecture uses $a[1]$ as the sentinel).
<!-- src: Uebung/Original/Übung 04.pdf p.4-14 -->

</details>

🧪 Practice → [Exercise class 04, example 1](Uebung/Aufgabe/04_Sortieren.md#ss2026--übung-04--beispiel-1) · [Sheet 05, task 4](Uebung/Aufgabe/04_Sortieren.md#ss2026--blatt-05--aufgabe-4)
