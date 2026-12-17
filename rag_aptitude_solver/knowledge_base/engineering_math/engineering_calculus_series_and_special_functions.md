# Engineering Calculus: Taylor Series, Leibniz Rule & Beta-Gamma Functions

## Successive Differentiation & Leibniz Theorem
- **Standard $n$-th Derivatives**:
  - $\frac{d^n}{dx^n}(e^{ax}) = a^n e^{ax}$; $\frac{d^n}{dx^n}(\sin(ax+b)) = a^n \sin\left(ax + b + \frac{n\pi}{2}\right)$.
  - $\frac{d^n}{dx^n}(ax+b)^m = m(m-1)\cdots(m-n+1) a^n (ax+b)^{m-n}$.
  - $\frac{d^n}{dx^n}\left(\frac{1}{ax+b}\right) = \frac{(-1)^n n!\, a^n}{(ax+b)^{n+1}}$.
- **Leibniz Theorem for $n$-th Derivative of Product $(uv)$**:
  $$(uv)_n = {}^nC_0 u_n v + {}^nC_1 u_{n-1} v_1 + {}^nC_2 u_{n-2} v_2 + \dots + {}^nC_n u v_n$$

## Taylor & Maclaurin Series Expansions
- **Taylor Series around $x = a$**: $f(x) = f(a) + f'(a)(x-a) + \frac{f''(a)}{2!}(x-a)^2 + \frac{f'''(a)}{3!}(x-a)^3 + \dots$
- **Key Maclaurin Series ($a = 0$)**:
  - $e^x = 1 + x + \frac{x^2}{2!} + \frac{x^3}{3!} + \dots$
  - $\sin x = x - \frac{x^3}{3!} + \frac{x^5}{5!} - \dots$; $\cos x = 1 - \frac{x^2}{2!} + \frac{x^4}{4!} - \dots$
  - $\ln(1 + x) = x - \frac{x^2}{2} + \frac{x^3}{3} - \frac{x^4}{4} + \dots$ ($|x| \le 1, x \ne -1$).
  - $(1 + x)^n = 1 + nx + \frac{n(n-1)}{2!}x^2 + \dots$ ($|x| < 1$).

## Improper Integrals: Beta and Gamma Functions
- **Gamma Function ($n > 0$)**: $\Gamma(n) = \int_0^\infty x^{n-1} e^{-x}\, dx$.
  - $\Gamma(n + 1) = n\Gamma(n)$; for positive integer $n$, $\Gamma(n + 1) = n!$.
  - Half-integer anchor: $\Gamma\left(\frac{1}{2}\right) = \sqrt{\pi}$.
  - Reflection formula: $\Gamma(n)\Gamma(1 - n) = \frac{\pi}{\sin(n\pi)}$ ($0 < n < 1$).
- **Beta Function ($m, n > 0$)**: $B(m, n) = \int_0^1 x^{m-1}(1 - x)^{n-1}\, dx = 2\int_0^{\pi/2} \sin^{2m-1}\theta \cos^{2n-1}\theta\, d\theta$.
- **Beta-Gamma Relation**: $B(m, n) = \frac{\Gamma(m)\Gamma(n)}{\Gamma(m + n)}$.
- **Wallis Formula**: $\int_0^{\pi/2} \sin^p x \cos^q x\, dx = \frac{\Gamma\left(\frac{p+1}{2}\right)\Gamma\left(\frac{q+1}{2}\right)}{2\,\Gamma\left(\frac{p+q+2}{2}\right)}$.

## Solved Example: Beta-Gamma Evaluation
**Question**: Evaluate $\int_0^{\infty} x^4 e^{-x}\, dx$ and $\int_0^{\pi/2} \sin^2 x \cos^2 x\, dx$.
**Steps**:
1. $\int_0^{\infty} x^4 e^{-x}\,dx = \Gamma(5) = 4! = 24$.
2. Using $p=2, q=2$: $\frac{\Gamma(3/2)\Gamma(3/2)}{2\Gamma(3)} = \frac{(\frac{1}{2}\sqrt{\pi})^2}{2 \cdot 2!} = \frac{\pi/4}{4} = \frac{\pi}{16}$.
**Final Answer**: 24 and pi/16
