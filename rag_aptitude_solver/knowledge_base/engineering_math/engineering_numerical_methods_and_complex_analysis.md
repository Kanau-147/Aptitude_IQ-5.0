# Engineering Numerical Methods & Complex Analysis

## 1. Root-Finding Numerical Algorithms
To solve $f(x) = 0$:
- **Bisection Method:** Requires $f(a)f(b) < 0$. Midpoint $c = \frac{a+b}{2}$; interval halves each step (linear convergence, guaranteed).
- **Regula-Falsi (False Position):** $c = \frac{a f(b) - b f(a)}{f(b) - f(a)}$.
- **Newton-Raphson Method:** $x_{n+1} = x_n - \frac{f(x_n)}{f'(x_n)}$ (quadratic convergence when $f'(x) \ne 0$).

## 2. Interpolation & Numerical Integration
- **Newton's Forward Difference Interpolation** (equally spaced $h$, near start $x_0$): $y(x_0 + ph) = y_0 + p\Delta y_0 + \frac{p(p-1)}{2!}\Delta^2 y_0 + \dots$
- **Lagrange Interpolation** (unequally spaced points): $P(x) = \sum_{i=0}^n y_i \prod_{j \ne i} \frac{x - x_j}{x_i - x_j}$.
- **Numerical Integration** over $[a, b]$ with $n$ equal subintervals of width $h = \frac{b-a}{n}$:
  - **Trapezoidal Rule** (any $n$): $\int_a^b y\,dx \approx \frac{h}{2}\left[(y_0 + y_n) + 2(y_1 + y_2 + \dots + y_{n-1})\right]$.
  - **Simpson's 1/3 Rule** ($n$ must be even): $\int_a^b y\,dx \approx \frac{h}{3}\left[(y_0 + y_n) + 4(y_1 + y_3 + \dots) + 2(y_2 + y_4 + \dots)\right]$.
  - **Simpson's 3/8 Rule** ($n$ multiple of 3): $\int_a^b y\,dx \approx \frac{3h}{8}\left[(y_0 + y_n) + 3(y_1 + y_2 + y_4 + \dots) + 2(y_3 + y_6 + \dots)\right]$.

## 3. Numerical Solution of ODEs ($y' = f(x, y), y(x_0) = y_0$)
- **Euler's Method:** $y_{n+1} = y_n + h f(x_n, y_n)$.
- **Runge-Kutta 4th Order (RK4):**
  - $k_1 = h f(x_n, y_n)$, $k_2 = h f(x_n + \frac{h}{2}, y_n + \frac{k_1}{2})$, $k_3 = h f(x_n + \frac{h}{2}, y_n + \frac{k_2}{2})$, $k_4 = h f(x_n + h, y_n + k_3)$.
  - $y_{n+1} = y_n + \frac{1}{6}(k_1 + 2k_2 + 2k_3 + k_4)$.

## 4. Complex Analysis (Analytic Functions & Residues)
Let $f(z) = u(x, y) + i v(x, y)$ where $z = x + iy$.
- **Cauchy-Riemann (C-R) Equations:** $f(z)$ is differentiable/analytic when continuous partials satisfy $u_x = v_y$ and $u_y = -v_x$ (Polar: $u_r = \frac{1}{r}v_\theta, v_r = -\frac{1}{r}u_\theta$).
- **Harmonic Functions:** Both $u$ and $v$ satisfy Laplace's equation ($\nabla^2 u = u_{xx} + u_{yy} = 0$).
- **Cauchy's Integral Formula:** $f(a) = \frac{1}{2\pi i}\oint_C \frac{f(z)}{z - a}\,dz$ for $a$ inside simple closed curve $C$.
- **Cauchy Residue Theorem:** $\oint_C f(z)\,dz = 2\pi i \sum \text{Res}(f, z_k)$ over poles inside $C$.
  - Simple pole at $z = a$: $\text{Res}(f, a) = \lim_{z \to a} (z - a)f(z)$.

## 5. Worked Example
**Problem:** Apply one Newton-Raphson step to find a root of $f(x) = x^2 - 5$ starting at $x_0 = 2$.
- $f(2) = 4 - 5 = -1$, $f'(x) = 2x \implies f'(2) = 4$.
- $x_1 = 2 - \frac{-1}{4} = 2 + 0.25 = \mathbf{2.25}$ (exact $\sqrt{5} \approx 2.236$).
