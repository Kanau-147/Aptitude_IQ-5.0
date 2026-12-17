# Engineering Laplace, Fourier & Z-Transforms

## 1. Standard Laplace Transforms
Defined for $t \ge 0$: $L\{f(t)\} = F(s) = \int_0^\infty e^{-st} f(t)\,dt$.
- $L\{1\} = \frac{1}{s}$ ($s > 0$)
- $L\{t^n\} = \frac{n!}{s^{n+1}}$ (or $\frac{\Gamma(n+1)}{s^{n+1}}$)
- $L\{e^{at}\} = \frac{1}{s - a}$ ($s > a$)
- $L\{\sin(at)\} = \frac{a}{s^2 + a^2}$, $L\{\cos(at)\} = \frac{s}{s^2 + a^2}$
- $L\{\sinh(at)\} = \frac{a}{s^2 - a^2}$, $L\{\cosh(at)\} = \frac{s}{s^2 - a^2}$

## 2. Laplace Operational Properties
- **First Shifting Theorem:** $L\{e^{at} f(t)\} = F(s - a)$.
- **Multiplication by $t^n$:** $L\{t^n f(t)\} = (-1)^n \frac{d^n}{ds^n} F(s)$.
- **Division by $t$:** $L\left\{\frac{f(t)}{t}\right\} = \int_s^\infty F(u)\,du$ (when $\lim_{t \to 0^+} \frac{f(t)}{t}$ exists).
- **Derivatives (for ODE Initial Value Problems):**
  - $L\{f'(t)\} = sF(s) - f(0)$
  - $L\{f''(t)\} = s^2 F(s) - sf(0) - f'(0)$
- **Unit Step (Heaviside) Function $u(t - a)$:** $L\{f(t - a)u(t - a)\} = e^{-as} F(s)$.
- **Convolution Theorem:** $L^{-1}\{F(s)G(s)\} = (f * g)(t) = \int_0^t f(u)g(t - u)\,du$.
- **Periodic Function (Period $T$):** $L\{f(t)\} = \frac{1}{1 - e^{-sT}} \int_0^T e^{-st} f(t)\,dt$.

## 3. Fourier Series & Fourier Transforms
For $f(x)$ defined over $(c, c + 2L)$:
$$f(x) = \frac{a_0}{2} + \sum_{n=1}^\infty \left(a_n \cos\frac{n\pi x}{L} + b_n \sin\frac{n\pi x}{L}\right)$$
- **Euler Formulas:**
  - $a_0 = \frac{1}{L}\int_c^{c+2L} f(x)\,dx$
  - $a_n = \frac{1}{L}\int_c^{c+2L} f(x)\cos\frac{n\pi x}{L}\,dx$
  - $b_n = \frac{1}{L}\int_c^{c+2L} f(x)\sin\frac{n\pi x}{L}\,dx$
- **Even / Odd Symmetry on $(-L, L)$:**
  - If $f(-x) = f(x)$ (**Even**): $b_n = 0$ (cosine series only).
  - If $f(-x) = -f(x)$ (**Odd**): $a_0 = a_n = 0$ (sine series only).
- **Fourier Transform Pair:** $\mathcal{F}\{f(x)\} = \int_{-\infty}^\infty f(x)e^{i\omega x}\,dx$.

## 4. Z-Transform Basics (Discrete-Time Signals)
Defined for sequence $\{x_n\}$: $Z\{x_n\} = X(z) = \sum_{n=0}^\infty x_n z^{-n}$.
- $Z\{1\} = \frac{z}{z - 1}$ ($|z| > 1$)
- $Z\{a^n\} = \frac{z}{z - a}$ ($|z| > |a|$)
- $Z\{n\} = \frac{z}{(z - 1)^2}$
- **Initial Value Theorem:** $x_0 = \lim_{z \to \infty} X(z)$; **Final Value Theorem:** $\lim_{n\to\infty} x_n = \lim_{z\to 1} (z - 1)X(z)$.

## 5. Worked Example
**Problem:** Find $L\{e^{3t} \cos(4t)\}$.
- Start with $L\{\cos(4t)\} = \frac{s}{s^2 + 16}$.
- Apply First Shifting Theorem ($s \to s - 3$): **$L\{e^{3t} \cos(4t)\} = \frac{s - 3}{(s - 3)^2 + 16}$**.
