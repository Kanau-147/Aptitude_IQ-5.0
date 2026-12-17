# 2nd PUC Mathematics

## Inverse Trigonometry, Matrices and Determinants
- Principal value ranges: $\sin^{-1} x \in [-\frac{\pi}{2}, \frac{\pi}{2}]$, $\cos^{-1} x \in [0, \pi]$, $\tan^{-1} x \in (-\frac{\pi}{2}, \frac{\pi}{2})$.
- $\sin^{-1} x + \cos^{-1} x = \frac{\pi}{2}$; $\tan^{-1} x + \cot^{-1} x = \frac{\pi}{2}$; $\tan^{-1} x + \tan^{-1} y = \tan^{-1}\left(\frac{x+y}{1-xy}\right)$ ($xy < 1$).
- Determinant of $2 \times 2$ matrix $\begin{pmatrix} a & b \\ c & d \end{pmatrix}$ is $ad - bc$.
- Determinant of $3 \times 3$ matrix: expand along any row/column using cofactor signs $(+,-,+)$.
- **Area of Triangle with vertices $(x_1,y_1), (x_2,y_2), (x_3,y_3)$:** $\Delta = \frac{1}{2} \left|\det \begin{pmatrix} x_1 & y_1 & 1 \\ x_2 & y_2 & 1 \\ x_3 & y_3 & 1 \end{pmatrix}\right|$; points are collinear iff $\Delta = 0$.
- Inverse exists when $|A| \ne 0$: $A^{-1} = \frac{1}{|A|}\operatorname{adj}(A)$; $(AB)^{-1} = B^{-1}A^{-1}$; $|kA| = k^n |A|$ for $n \times n$ matrix; $A(\operatorname{adj} A) = |A|I$.
- **Cramer's Rule (Linear System $AX = B$):** When $\Delta = |A| \ne 0$, unique solution is $x = \frac{\Delta_1}{\Delta}, y = \frac{\Delta_2}{\Delta}, z = \frac{\Delta_3}{\Delta}$, where $\Delta_i$ replaces column $i$ of $A$ with $B$.

## Continuity, Differentiability & Applications of Derivatives
- Function $f(x)$ is continuous at $x=a$ iff $\lim_{x \to a^-} f(x) = \lim_{x \to a^+} f(x) = f(a)$.
- Chain rule: $\frac{d}{dx} f(g(x)) = f'(g(x)) \cdot g'(x)$; $\frac{d}{dx}(\tan^{-1} x) = \frac{1}{1+x^2}$; $\frac{d}{dx}(\sin^{-1} x) = \frac{1}{\sqrt{1-x^2}}$; $\frac{d}{dx}(a^x) = a^x \ln a$.
- Parametric differentiation: $\frac{dy}{dx} = \frac{dy/dt}{dx/dt}$; Logarithmic differentiation applies when differentiating $[f(x)]^{g(x)}$.
- **Maxima & Minima (Second Derivative Test):** At critical point $f'(c) = 0$: if $f''(c) < 0 \implies$ local maximum; if $f''(c) > 0 \implies$ local minimum.
- Tangent slope at $(x_1, y_1)$ is $m = f'(x_1)$; normal slope $= -\frac{1}{f'(x_1)}$.

## Integrals and Applications of Integrals
- Standard Integrals:
  - $\int x^n \, dx = \frac{x^{n+1}}{n+1} + C$ ($n \ne -1$); $\int \frac{1}{x} \, dx = \ln|x| + C$.
  - $\int e^x \, dx = e^x + C$; $\int \sin x \, dx = -\cos x + C$; $\int \cos x \, dx = \sin x + C$; $\int \sec^2 x \, dx = \tan x + C$; $\int \sec x \tan x \, dx = \sec x + C$.
  - $\int \frac{1}{a^2+x^2} \, dx = \frac{1}{a}\tan^{-1}\left(\frac{x}{a}\right) + C$; $\int \frac{1}{x^2 - a^2} \, dx = \frac{1}{2a}\ln\left|\frac{x-a}{x+a}\right| + C$; $\int \frac{1}{a^2 - x^2} \, dx = \frac{1}{2a}\ln\left|\frac{a+x}{a-x}\right| + C$.
  - $\int \frac{dx}{\sqrt{a^2 - x^2}} = \sin^{-1}\left(\frac{x}{a}\right) + C$; $\int \frac{dx}{\sqrt{x^2 \pm a^2}} = \ln\left|x + \sqrt{x^2 \pm a^2}\right| + C$.
  - $\int \sqrt{a^2 - x^2}\,dx = \frac{x}{2}\sqrt{a^2-x^2} + \frac{a^2}{2}\sin^{-1}\left(\frac{x}{a}\right) + C$.
  - **Cancellation Integral:** $\int e^x [f(x) + f'(x)]\,dx = e^x f(x) + C$.
- Integration by Parts (ILATE rule): $\int u \, v \, dx = u \int v \, dx - \int \left(u' \int v \, dx\right) dx$.
- Definite Integral: $\int_a^b f(x)\,dx = F(b) - F(a)$ where $F'(x) = f(x)$; King's Property: $\int_0^a f(x)\,dx = \int_0^a f(a-x)\,dx$; Odd/Even rule on $[-a,a]$.
- Area bounded between $y = f(x)$ and $x$-axis on $[a,b]$: $\int_a^b |f(x)|\,dx$; between two curves: $\int_a^b |f(x) - g(x)|\,dx$.

## Differential Equations, Vectors and 3D Geometry
- Order = highest derivative order; Degree = power of highest-order derivative (when polynomial in derivatives).
- First-order Linear DE in $y$: $\frac{dy}{dx} + Py = Q$ has Integrating Factor $\text{IF} = e^{\int P\,dx}$ and solution $y \cdot \text{IF} = \int Q \cdot \text{IF}\,dx + C$.
- First-order Linear DE in $x$: $\frac{dx}{dy} + P_1 x = Q_1$ has $\text{IF} = e^{\int P_1\,dy}$ and solution $x \cdot \text{IF} = \int Q_1 \cdot \text{IF}\,dy + C$.
- Dot product: $\vec{a}\cdot\vec{b} = a_1 b_1 + a_2 b_2 + a_3 b_3 = |\vec{a}||\vec{b}|\cos\theta$; perpendicular iff $\vec{a}\cdot\vec{b} = 0$.
- Cross product magnitude: $|\vec{a} \times \vec{b}| = |\vec{a}||\vec{b}|\sin\theta$; unit vector $\hat{a} = \frac{\vec{a}}{|\vec{a}|}$; area of triangle $= \frac{1}{2}|\vec{a} \times \vec{b}|$.
- Line direction cosines: $l^2 + m^2 + n^2 = 1$.

## Conditional Probability, Bayes' Theorem & Linear Programming
- Conditional Probability: $P(A|B) = \frac{P(A \cap B)}{P(B)}$ ($P(B) > 0$).
- Bayes' Theorem: $P(E_i | A) = \frac{P(E_i) P(A | E_i)}{\sum_j P(E_j) P(A | E_j)}$.
- Linear Programming: Optimal maximum/minimum of objective function $Z = ax + by$ occurs at a corner point of the feasible region.
