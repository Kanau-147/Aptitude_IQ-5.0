# Algebraic Inequalities, Progressions (AP, GP, HP) and Functions

## Arithmetic, Geometric and Harmonic Progressions
- **Arithmetic Progression (AP)**: First term $a$, common difference $d$:
  - $T_n = a + (n - 1)d$; $S_n = \frac{n}{2}[2a + (n - 1)d] = \frac{n}{2}(a + l)$.
- **Geometric Progression (GP)**: First term $a$, common ratio $r$:
  - $T_n = a r^{n-1}$; $S_n = a\frac{r^n - 1}{r - 1}$ ($r \ne 1$); Infinite sum $S_\infty = \frac{a}{1 - r}$ ($|r| < 1$).
- **Harmonic Progression (HP)**: $a, b, c$ are in HP iff $\frac{1}{a}, \frac{1}{b}, \frac{1}{c}$ are in AP. Harmonic Mean of $a, b$: $HM = \frac{2ab}{a + b}$.
- **Means Inequality ($a, b > 0$)**: $AM \ge GM \ge HM$ and $GM^2 = AM \cdot HM$, where $AM = \frac{a+b}{2}$, $GM = \sqrt{ab}$, $HM = \frac{2ab}{a+b}$.
  - Useful for finding minimum value of $x + \frac{k}{x}$ ($x > 0$): by AM-GM, $x + \frac{k}{x} \ge 2\sqrt{k}$.

## Quadratic Inequalities, Wavy Curve Method & Modulus
- **Factorized Polynomial Inequality**: Arrange $(x - r_1)(x - r_2)\cdots > 0$ with positive leading $x$-coefficients; mark roots on a number line, start with `+` on the rightmost interval, and alternate signs across odd-power roots (do not flip sign across even-power factors like $(x-2)^2$).
- **Modulus Inequalities**:
  - $|x - a| \le d \iff a - d \le x \le a + d$.
  - $|x - a| \ge d \iff x \le a - d \text{ or } x \ge a + d$.
  - Triangle Inequality: $|a + b| \le |a| + |b|$.

## Functions & Functional Equations
- **Domain Checks**: Denominator $\ne 0$; inside even root $\ge 0$; inside $\log$ strictly $> 0$.
- **Even / Odd Functions**: $f(-x) = f(x)$ (even, symmetric about $y$-axis); $f(-x) = -f(x)$ (odd, symmetric about origin).
- **Floor & Fractional Part**: $x = \lfloor x \rfloor + \{x\}$, where $0 \le \{x\} < 1$.

## Solved Example: AM-GM Minimum Value & AP/GP
**Question**: Find the minimum value of $x + \frac{16}{x}$ for $x > 0$, and the infinite sum of $12 + 6 + 3 + \dots$
**Steps**:
1. By AM-GM: $\frac{x + 16/x}{2} \ge \sqrt{x \cdot \frac{16}{x}} = 4 \implies x + \frac{16}{x} \ge 8$ (equality at $x = 4$).
2. Infinite GP with $a = 12, r = \frac{1}{2}$: $S_\infty = \frac{12}{1 - 1/2} = 24$.
**Final Answer**: 8 and 24
