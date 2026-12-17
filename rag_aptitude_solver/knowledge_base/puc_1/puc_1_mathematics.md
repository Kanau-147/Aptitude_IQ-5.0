# 1st PUC Mathematics

## Sets, Relations and Functions
- Number of subsets of a set with $n$ elements $= 2^n$; proper subsets $= 2^n - 1$.
- Inclusion-Exclusion: $n(A \cup B) = n(A) + n(B) - n(A \cap B)$ and $n(A \cup B \cup C) = n(A) + n(B) + n(C) - n(A \cap B) - n(B \cap C) - n(C \cap A) + n(A \cap B \cap C)$.
- Number of relations from $A$ ($m$ elements) to $B$ ($n$ elements) $= 2^{mn}$.

## Trigonometric Functions & Identities
- Radians to Degrees: $180^\circ = \pi \text{ rad}$. Quadrant sign rule (`ASTC`): All positive in QI, $\sin/\csc$ in QII, $\tan/\cot$ in QIII, $\cos/\sec$ in QIV.
- Sum & Difference: $\sin(A \pm B) = \sin A \cos B \pm \cos A \sin B$; $\cos(A \pm B) = \cos A \cos B \mp \sin A \sin B$; $\tan(A \pm B) = \frac{\tan A \pm \tan B}{1 \mp \tan A \tan B}$.
- Double & Triple Angle: $\sin 2\theta = 2\sin\theta\cos\theta$; $\cos 2\theta = \cos^2\theta - \sin^2\theta = 2\cos^2\theta - 1 = 1 - 2\sin^2\theta$; $\sin 3\theta = 3\sin\theta - 4\sin^3\theta$; $\cos 3\theta = 4\cos^3\theta - 3\cos\theta$.
- Sum-to-Product ($C, D$ Formulas):
  - $\sin C + \sin D = 2\sin\frac{C+D}{2}\cos\frac{C-D}{2}$; $\sin C - \sin D = 2\cos\frac{C+D}{2}\sin\frac{C-D}{2}$.
  - $\cos C + \cos D = 2\cos\frac{C+D}{2}\cos\frac{C-D}{2}$; $\cos C - \cos D = -2\sin\frac{C+D}{2}\sin\frac{C-D}{2}$.
- Product-to-Sum: $2\sin A\cos B = \sin(A+B)+\sin(A-B)$; $2\cos A\cos B = \cos(A+B)+\cos(A-B)$; $2\sin A\sin B = \cos(A-B)-\cos(A+B)$.
- General Solutions ($n \in \mathbb{Z}$): $\sin\theta = \sin\alpha \implies \theta = n\pi + (-1)^n \alpha$; $\cos\theta = \cos\alpha \implies \theta = 2n\pi \pm \alpha$; $\tan\theta = \tan\alpha \implies \theta = n\pi + \alpha$.

## Complex Numbers, Linear Inequalities, Mathematical Induction and Binomial Theorem
- $i^2 = -1$, $i^3 = -i$, $i^4 = 1$; for $z = a + ib$, modulus $|z| = \sqrt{a^2 + b^2}$, conjugate $\bar{z} = a - ib$, $z \bar{z} = |z|^2$, multiplicative inverse $z^{-1} = \frac{\bar{z}}{|z|^2}$.
- Multiplying or dividing a linear inequality by a negative number reverses the inequality sign.
- Principle of Mathematical Induction (PMI): To prove $P(n)$ for all $n \in \mathbb{N}$: (1) Base Case verify $P(1)$ is true; (2) Inductive Hypothesis assume $P(k)$ holds; (3) Inductive Step prove $P(k+1)$ follows from $P(k)$.
- Binomial expansion: $(a + b)^n = \sum_{r=0}^{n} {}^nC_r a^{n-r} b^r$; general term $T_{r+1} = {}^nC_r a^{n-r} b^r$; middle term is $T_{\frac{n}{2}+1}$ if $n$ is even, or $T_{\frac{n+1}{2}}$ and $T_{\frac{n+3}{2}}$ if $n$ is odd.
- Sum of binomial coefficients: ${}^nC_0 + {}^nC_1 + \dots + {}^nC_n = 2^n$; alternating sum ${}^nC_0 - {}^nC_1 + {}^nC_2 - \dots = 0$.

## Domain & Range Quick Reference
- $\frac{1}{f(x)}$: Domain excludes $f(x) = 0$.
- $\sqrt{f(x)}$: Domain requires $f(x) \ge 0$; range $\ge 0$.
- $\ln(f(x))$ or $\log_a(f(x))$: Domain requires $f(x) > 0$ (and base $a > 0, a \ne 1$).
- $\sin^{-1} x, \cos^{-1} x$: Domain $[-1, 1]$.

## Geometric Progressions (Sequences & Series)
- $n$-th term of GP: $a_n = a r^{n-1}$.
- Sum of $n$ terms of GP ($r \ne 1$): $S_n = a\frac{r^n - 1}{r - 1} = a\frac{1 - r^n}{1 - r}$.
- Sum to infinity ($|r| < 1$): $S_\infty = \frac{a}{1 - r}$.
- Relationship: $\text{AM} \ge \text{GM} \ge \text{HM}$, where $\text{AM} = \frac{a+b}{2}$ and $\text{GM} = \sqrt{ab}$.

## Straight Lines & Conic Sections
- Slope $m = \frac{y_2 - y_1}{x_2 - x_1}$; Point-slope line: $y - y_1 = m(x - x_1)$; Distance from point $(x_0, y_0)$ to line $ax + by + c = 0$ is $\frac{|ax_0 + by_0 + c|}{\sqrt{a^2 + b^2}}$.
- Parallel lines: $m_1 = m_2$; Perpendicular lines: $m_1 m_2 = -1$. Angle $\theta$ between lines: $\tan\theta = \left|\frac{m_2 - m_1}{1 + m_1 m_2}\right|$.
- Circle center $(h,k)$ radius $r$: $(x-h)^2 + (y-k)^2 = r^2$.
- Parabola $y^2 = 4ax$: focus $(a,0)$, directrix $x = -a$, latus rectum $= 4a$.
- Ellipse $\frac{x^2}{a^2} + \frac{y^2}{b^2} = 1$ ($a > b$): $c^2 = a^2 - b^2$, eccentricity $e = \frac{c}{a} < 1$, latus rectum $= \frac{2b^2}{a}$.
- Hyperbola $\frac{x^2}{a^2} - \frac{y^2}{b^2} = 1$: $c^2 = a^2 + b^2$, eccentricity $e = \frac{c}{a} > 1$, latus rectum $= \frac{2b^2}{a}$.

## Limits and Derivatives
- Standard Limits: $\lim_{x \to 0} \frac{\sin x}{x} = 1$, $\lim_{x \to 0} \frac{\tan x}{x} = 1$, $\lim_{x \to 0} \frac{e^x - 1}{x} = 1$, $\lim_{x \to 0} \frac{\ln(1+x)}{x} = 1$, $\lim_{x \to a} \frac{x^n - a^n}{x - a} = n a^{n-1}$.
- Power rule: $\frac{d}{dx}(x^n) = n x^{n-1}$; $\frac{d}{dx}(\sin x) = \cos x$; $\frac{d}{dx}(\cos x) = -\sin x$; $\frac{d}{dx}(\tan x) = \sec^2 x$; $\frac{d}{dx}(e^x) = e^x$; $\frac{d}{dx}(\ln x) = \frac{1}{x}$.
- Product rule: $(uv)' = u'v + uv'$; Quotient rule: $(u/v)' = \frac{u'v - uv'}{v^2}$.
