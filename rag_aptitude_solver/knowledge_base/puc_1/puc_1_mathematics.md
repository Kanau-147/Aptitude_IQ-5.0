# 1st PUC Mathematics

## Sets, Relations and Functions
- Number of subsets of a set with $n$ elements $= 2^n$; proper subsets $= 2^n - 1$.
- Inclusion-Exclusion: $n(A \cup B) = n(A) + n(B) - n(A \cap B)$ and $n(A \cup B \cup C) = n(A) + n(B) + n(C) - n(A \cap B) - n(B \cap C) - n(C \cap A) + n(A \cap B \cap C)$.
- Number of relations from $A$ ($m$ elements) to $B$ ($n$ elements) $= 2^{mn}$.

## Trigonometric Functions & Identities
- Radians to Degrees: $180^\circ = \pi \text{ rad}$. Quadrant sign rule (`ASTC`): All positive in QI, $\sin/\csc$ in QII, $\tan/\cot$ in QIII, $\cos/\sec$ in QIV.
- Sum & Difference: $\sin(A \pm B) = \sin A \cos B \pm \cos A \sin B$; $\cos(A \pm B) = \cos A \cos B \mp \sin A \sin B$.
- Double Angle: $\sin 2\theta = 2\sin\theta\cos\theta$; $\cos 2\theta = \cos^2\theta - \sin^2\theta = 2\cos^2\theta - 1 = 1 - 2\sin^2\theta$.
- General Solutions ($n \in \mathbb{Z}$): $\sin\theta = \sin\alpha \implies \theta = n\pi + (-1)^n \alpha$; $\cos\theta = \cos\alpha \implies \theta = 2n\pi \pm \alpha$; $\tan\theta = \tan\alpha \implies \theta = n\pi + \alpha$.

## Complex Numbers, Linear Inequalities and Binomial Theorem
- $i^2 = -1$, $i^3 = -i$, $i^4 = 1$; for $z = a + ib$, modulus $|z| = \sqrt{a^2 + b^2}$, conjugate $\bar{z} = a - ib$, $z \bar{z} = |z|^2$.
- Multiplying or dividing a linear inequality by a negative number reverses the inequality sign.
- Binomial expansion: $(a + b)^n = \sum_{r=0}^{n} {}^nC_r a^{n-r} b^r$; general term $T_{r+1} = {}^nC_r a^{n-r} b^r$.
- Sum of binomial coefficients: ${}^nC_0 + {}^nC_1 + \dots + {}^nC_n = 2^n$.

## Geometric Progressions (Sequences & Series)
- $n$-th term of GP: $a_n = a r^{n-1}$.
- Sum of $n$ terms of GP ($r \ne 1$): $S_n = a\frac{r^n - 1}{r - 1} = a\frac{1 - r^n}{1 - r}$.
- Sum to infinity ($|r| < 1$): $S_\infty = \frac{a}{1 - r}$.
- Relationship: $\text{AM} \ge \text{GM}$, where $\text{AM} = \frac{a+b}{2}$ and $\text{GM} = \sqrt{ab}$.

## Straight Lines & Conic Sections
- Slope $m = \frac{y_2 - y_1}{x_2 - x_1}$; Point-slope line: $y - y_1 = m(x - x_1)$; Distance from point $(x_0, y_0)$ to line $ax + by + c = 0$ is $\frac{|ax_0 + by_0 + c|}{\sqrt{a^2 + b^2}}$.
- Parallel lines: $m_1 = m_2$; Perpendicular lines: $m_1 m_2 = -1$.
- Circle center $(h,k)$ radius $r$: $(x-h)^2 + (y-k)^2 = r^2$.
- Parabola $y^2 = 4ax$: focus $(a,0)$, directrix $x = -a$, latus rectum $= 4a$.
- Ellipse $\frac{x^2}{a^2} + \frac{y^2}{b^2} = 1$ ($a > b$): $c^2 = a^2 - b^2$, eccentricity $e = \frac{c}{a} < 1$.

## Limits and Derivatives
- Standard Limits: $\lim_{x \to 0} \frac{\sin x}{x} = 1$, $\lim_{x \to 0} \frac{\tan x}{x} = 1$, $\lim_{x \to 0} \frac{e^x - 1}{x} = 1$, $\lim_{x \to a} \frac{x^n - a^n}{x - a} = n a^{n-1}$.
- Power rule: $\frac{d}{dx}(x^n) = n x^{n-1}$; $\frac{d}{dx}(\sin x) = \cos x$; $\frac{d}{dx}(\cos x) = -\sin x$; $\frac{d}{dx}(e^x) = e^x$; $\frac{d}{dx}(\ln x) = \frac{1}{x}$.
- Product rule: $(uv)' = u'v + uv'$; Quotient rule: $(u/v)' = \frac{u'v - uv'}{v^2}$.
