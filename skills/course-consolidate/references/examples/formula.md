<!-- Reference section (formula / method type): the depth and way of explaining the learning chain should reach. Written for Numerische Mathematik 7.2 (conjugate gradients) following the learning chain and the cold-read rules, translated. Layout comes from the style file; the content depth comes from here. -->

### 7.2 Conjugate gradients (cg-Verfahren)

**Main line in one sentence:** turn $Ax=b$ into "find the lowest point of the bowl-shaped function $\Phi$", then walk to the lowest point along mutually conjugate directions, each direction only once, so at most $N$ steps are needed.

This section uses one example throughout: $A=\begin{pmatrix}1&-1\\-1&3\end{pmatrix}$, $b=\begin{pmatrix}1\\1\end{pmatrix}$. Its solution is $x^*=\begin{pmatrix}2\\1\end{pmatrix}$ (check: $2-1=1$, $-2+3=1$). Below, $N$ is the number of unknowns; in the example $N=2$.

**1. The problem it solves**

When $N$ is in the millions, the LR/Cholesky factorisation of chapter 2 has two problems:

1. It fills many zeros of $A$ with non-zeros (fill-in), so it no longer fits in memory.
2. It costs $\mathcal O(N^3)$ operations.

We want a method that

1. only multiplies $A$ by vectors and never changes or factorises $A$,
2. improves the approximation in every step, so we can stop at any time,
3. is faster than Jacobi or Gauß-Seidel (7.1).

Conjugate gradients does all three; the price is that $A$ must be **symmetric positive definite** (spd, chapter 0). <!-- src: Vorlesung/Skript.pdf p.105 -->

**2. Intuition: from "solve the system" to "find the bottom of the bowl"**

Define the quadratic function (lecture notation)

$$\Phi(x)=\tfrac12x^\top Ax-x^\top b .$$

Its gradient is $\operatorname{grad}\Phi(x)=Ax-b$ (this uses that $A$ is symmetric), so the lowest point of $\Phi$ and the solution of $Ax=b$ are the same point. Positive definiteness makes $\Phi$ a bowl that opens upwards, with exactly one lowest point. This is the lecture's Theorem 35.

<details><summary>Derivation (Theorem 35; exams ask for this proof)</summary>

Take any direction $y$ and number $\lambda$ and expand:

$$\Phi(x+\lambda y)-\Phi(x)=\tfrac12\lambda^2\,y^\top Ay+\lambda\,y^\top(Ax-b)$$

The right side is a quadratic function of $\lambda$ with leading coefficient $\tfrac12y^\top Ay>0$ ($A$ positive definite). It is $\ge0$ for all $\lambda$ exactly when the linear term vanishes: $y^\top(Ax-b)=0$ for all $y$, i.e. $Ax=b$. $\blacksquare$

</details>

In the example, the contour lines of $\Phi$ are **tilted ellipses** around the bottom $x^*=(2,1)$.

The natural way to find the bottom: pick a direction, walk along that line to its lowest point (a "line search"), then pick another direction and repeat. The question is which directions to pick.

- **Steepest descent** always walks downhill as steeply as possible. That direction is the negative gradient $-(Ax^k-b)=b-Ax^k$, called the residual $r^k$.
- In a long, narrow elliptical bowl, steepest descent **zigzags**: the second step spoils what the first step had already optimised. The example below computes this.

The idea of conjugate gradients: **choose the directions so that walking along a later direction never spoils the lowest point already reached along the earlier ones.** Then each direction needs only one walk.

**3. Derivation idea: why "conjugate", and why at most $N$ steps**

1. **A round bowl is easy.** If $A=I$, the contour lines are circles and the bottom is $b$. Walk to the lowest point along the $x_1$ direction, then along the $x_2$ direction: two steps reach the bottom, and the second does not spoil the first, because the two directions are **perpendicular**.
2. **Make the elliptical bowl round first.** With the coordinates $z=A^{1/2}x$ ($A^{1/2}$ is the spd matrix with $A^{1/2}A^{1/2}=A$; every spd matrix has one) the ellipses become circles. Two directions $u,v$ that are perpendicular in the new coordinates satisfy $u^\top Av=0$ in the original ones, i.e. their $A$ inner product $\langle u,v\rangle_A=u^\top Av$ (section 0.5) is zero. Such directions are called **$A$-orthogonal** or **conjugate**. (Supplement (not in the lecture). The lecture's Figure 7.3 shows exactly this round picture: in the $\|\cdot\|_A$ geometry the contour lines are circles, $x^{k+1}$ is where the line $x^k+\alpha d^k$ touches a circle, and the new direction $d^{k+1}$, perpendicular to $d^k$, points straight to the centre, while the residual $r^{k+1}$ does not.) <!-- src: supplement -->
3. **Conjugate directions don't interfere.** Let $d^0,\dots,d^{N-1}$ be mutually conjugate and put $x=x^0+\sum_i c_id^i$ into $\Phi$. All cross terms $c_ic_j\langle d^i,d^j\rangle_A$ vanish:
   $$\Phi(x)=\Phi(x^0)+\sum_{i}\Big(\tfrac12c_i^2\langle d^i,d^i\rangle_A-c_i\langle r^0,d^i\rangle\Big)$$
   Each $c_i$ appears only in its own term, so the coefficients can be fixed one at a time, and a fixed one never changes again.
4. **Hence at most $N$ steps.** $\mathbb R^N$ holds at most $N$ mutually conjugate non-zero vectors, and they are linearly independent. Once all $N$ coefficients are fixed we are at the bottom: this is Theorem 36, "after at most $N$ steps cg gives the exact solution". <!-- src: Vorlesung/Skript.pdf p.107-108 -->
5. **Building conjugate directions cheaply.** The new steepest direction $r^{k+1}$ is usually not conjugate to the old direction $d^k$. Gram-Schmidt removes its $A$ component along $d^k$: $d^{k+1}=r^{k+1}+\beta_kd^k$, with $\beta_k$ chosen so that $\langle d^{k+1},d^k\rangle_A=0$.
6. **Removing the last direction is enough.** The older directions $d^0,\dots,d^{k-1}$ need no correction: $r^{k+1}$ is already conjugate to them. This is why cg only stores two or three vectors.

<details><summary>Why removing the last direction is enough (supplement (not in the lecture); exams only need the result)</summary>

Let $K_j=\operatorname{span}\{r^0,Ar^0,\dots,A^{j-1}r^0\}$. By construction $d^0,\dots,d^k$ span $K_{k+1}$, and the exact line searches make $r^{k+1}$ (Euclidean) orthogonal to $K_{k+1}$. For $j<k$, $Ad^j\in K_{j+2}\subseteq K_{k+1}$, so $\langle r^{k+1},d^j\rangle_A=(r^{k+1})^\top Ad^j=0$. $r^{k+1}$ is already conjugate to these old directions; only $d^k$ is left. <!-- src: supplement -->

</details>

**4. The formulas: what one cg step does**

Notation: $x^k$ is the approximation after step $k$; $r^k=b-Ax^k$ is the residual, also the steepest descent direction of $\Phi$ at $x^k$; $d^k$ is the direction actually walked in this step; $\alpha_k$ is the step length; $\beta_k$ says how much of the old direction goes into the next one. $\langle u,v\rangle=u^\top v$ is the ordinary inner product, $\langle u,v\rangle_A=u^\top Av$ the $A$ inner product.

1. **Step length: walk to the lowest point on the line through $x^k$ in direction $d^k$.** With $\varphi(\alpha)=\Phi(x^k+\alpha d^k)$, $\varphi'(\alpha)=0$ gives
   $$\alpha_k=\frac{\langle r^k,d^k\rangle}{\langle d^k,d^k\rangle_A}$$
   The numerator is the ordinary inner product, the denominator the $A$ inner product; $\varphi''=\langle d^k,d^k\rangle_A>0$, so this is the lowest point.
2. **Update solution and residual:**
   $$x^{k+1}=x^k+\alpha_kd^k,\qquad r^{k+1}=r^k-\alpha_kAd^k$$
   The second formula comes from expanding $r^{k+1}=b-A(x^k+\alpha_kd^k)$. It reuses $Ad^k$, so no second multiplication by $A$ is needed.
3. **New direction:**
   $$d^{k+1}=r^{k+1}+\beta_kd^k,\qquad \beta_k=-\frac{\langle r^{k+1},d^k\rangle_A}{\langle d^k,d^k\rangle_A}$$

The lecture's algorithm uses equivalent simpler formulas (Remark 49), with only two inner products per step:

$$\alpha_k=\frac{\langle r^k,r^k\rangle}{\langle d^k,d^k\rangle_A},\qquad \beta_k=\frac{\langle r^{k+1},r^{k+1}\rangle}{\langle r^k,r^k\rangle}$$

<details><summary>Derivation (where the simpler formulas come from)</summary>

- $\alpha_k$: $d^k=r^k+\beta_{k-1}d^{k-1}$, and after the line search $r^k\perp d^{k-1}$ (that is $\varphi'=0$), so $\langle r^k,d^k\rangle=\langle r^k,r^k\rangle$.
- $\beta_k$: by step 2, $Ad^k=(r^k-r^{k+1})/\alpha_k$. Substitute this, and use $r^{k+1}\perp r^k$ and $\alpha_k\langle d^k,d^k\rangle_A=\langle r^k,r^k\rangle$: $\beta_k=\langle r^{k+1},r^{k+1}\rangle/\langle r^k,r^k\rangle$. <!-- src: Vorlesung/Skript.pdf p.108; supplement -->

</details>

**The algorithm** (lecture): start at $x^0$, set $d^0=r^0=b-Ax^0$. While $\|r^k\|>\varepsilon\|b\|$ ($\varepsilon$ is a tolerance you choose), compute in turn $Ad^k$, $\alpha_k$, $x^{k+1}$, $r^{k+1}$, $\beta_k$, $d^{k+1}$. <!-- src: Vorlesung/Skript.pdf p.108 -->

**5. When to use it and what it needs**

- **$A$ must be symmetric positive definite.**
  - If $A$ is not symmetric, $\operatorname{grad}\Phi=\tfrac12(A+A^\top)x-b$, and the bottom of the bowl solves a different system.
  - If $A$ is not positive definite, $\Phi$ has no bottom (it is a saddle), and the denominator $\langle d^k,d^k\rangle_A$ can be $0$ or negative.
  - For a general $A$, solve the normal equations $A^\top Ax=A^\top b$ instead (7.2.4).
- **Large sparse $A$:** the main work per step is one product $Ad^k$, about $N^2$ operations for a dense matrix and of the order of the number of non-zeros for a sparse one; everything else is $\mathcal O(N)$ inner products and vector updates.
- **In practice cg does not run $N$ steps:** $N$ is large and rounding errors destroy exact conjugacy. It usually stops long before, when $\|r^k\|\le\varepsilon\|b\|$ (the lecture's stopping rule).
- **How fast it converges** depends on the eigenvalues of $A$ (details in 7.2.2):
  - if $A$ has only $L$ distinct eigenvalues, at most $L$ steps give the exact solution;
  - in general the error after $k$ steps (measured in $\|\cdot\|_A$) is at most $2\big(\frac{\sqrt\kappa-1}{\sqrt\kappa+1}\big)^k$ times the initial error, $\kappa=\operatorname{cond}_2(A)$. The closer $\kappa$ is to $1$, the faster.

**6. Example: two steps to the bottom, compared with steepest descent**

<details><summary>Example (same $A$ and $b$, start $x^0=(0,0)^\top$)</summary>

First check the condition: $A$ is symmetric; $a_{11}=1>0$ and $\det A=3-1=2>0$, so $A$ is spd.

| Step | Compute | Result |
| --- | --- | --- |
| 0 | $r^0=b-Ax^0$, $d^0=r^0$ | $(1,1)^\top$ |
| 0 | $Ad^0$ | $(1-1,\,-1+3)^\top=(0,2)^\top$ |
| 0 | $\alpha_0=\dfrac{\langle r^0,r^0\rangle}{\langle d^0,Ad^0\rangle}=\dfrac{1+1}{0+2}$ | $1$ |
| 0 | $x^1=x^0+\alpha_0d^0$ | $(1,1)^\top$ |
| 0 | $r^1=r^0-\alpha_0Ad^0$ | $(1,-1)^\top$ |
| 0 | $\beta_0=\dfrac{\langle r^1,r^1\rangle}{\langle r^0,r^0\rangle}=\dfrac22$ | $1$ |
| 0 | $d^1=r^1+\beta_0d^0$ | $(2,0)^\top$ |
| 1 | $Ad^1$ | $(2,-2)^\top$ |
| 1 | $\alpha_1=\dfrac{\langle r^1,r^1\rangle}{\langle d^1,Ad^1\rangle}=\dfrac{2}{4}$ | $\tfrac12$ |
| 1 | $x^2=x^1+\alpha_1d^1$ | $(2,1)^\top=x^*$ ✓ |
| 1 | $r^2=r^1-\alpha_1Ad^1$ | $(0,0)^\top$, stop |

Check conjugacy: $\langle d^1,d^0\rangle_A=(d^1)^\top Ad^0=(2,0)\cdot(0,2)=0$ ✓. $N=2$ and two steps are exact, as Theorem 36 says. The eigenvalues of $A$ are $2\pm\sqrt2$, two distinct values, matching "at most $L=2$ steps".

**Compared with steepest descent:** its first step is the same as cg's ($d^0=r^0$) and also reaches $x^1=(1,1)^\top$. In the second step it walks along $r^1=(1,-1)^\top$:

$$\alpha=\frac{\langle r^1,r^1\rangle}{\langle r^1,Ar^1\rangle}=\frac{2}{(1,-1)\cdot(2,-4)}=\frac26=\frac13,\qquad x=(1,1)^\top+\tfrac13(1,-1)^\top=\big(\tfrac43,\tfrac23\big)^\top$$

The new residual is $(\tfrac13,\tfrac13)^\top$, **parallel** to the first direction $(1,1)^\top$: it has to walk back along the first direction, which is the zigzag. Heights in the bowl: $\Phi(x^1)=-1$; after the second steepest descent step $\Phi=-\tfrac43$; after the second cg step $\Phi=-\tfrac32$, the minimum.

</details>

**7. Common mistakes**

1. **Wrong sign of the residual.** The lecture uses $r^k=b-Ax^k$; with $Ax^k-b$ the direction flips and $\alpha_k$ becomes negative.
2. **Forgetting $A$ in the denominator.** The denominator of $\alpha_k$ is $\langle d^k,d^k\rangle_A=(d^k)^\top Ad^k$, not $\|d^k\|^2$; the numerator is the ordinary inner product.
3. **Using cg without checking the conditions.** When asked "can cg be used", check symmetry first, then positive definiteness. Symmetric but not positive definite is not enough.
4. **Believing "exact after $N$ steps" in practice.** It only holds in exact arithmetic; in practice cg stops at $\|r^k\|\le\varepsilon\|b\|$. This rule is relative: multiplying the whole system by a number does not change it (the same principle as Newton's stopping rule in 3.1).
5. **Computing $Ad^k$ twice per step.** $\alpha_k$ and $r^{k+1}$ use the same $Ad^k$; store it. When exams ask for the cost per step, the answer is "one matrix-vector product plus a few $\mathcal O(N)$ operations".

📝 Exam → [SS26 task 6: equivalent minimisation, one step in words, finite termination, spectrum](Altklausur/Aufgabe/07_Iterative_LGS.md#ss26--aufgabe-6)
