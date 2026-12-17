# Engineering Differential Equations (ODEs & PDEs)

## 1. Higher-Order Linear ODEs with Constant Coefficients
Equation form: $f(D)y = Q(x)$, where $D = \frac{d}{dx}$.
Complete solution: **$y = \text{C.F.} + \text{P.I.}$** (Complementary Function + Particular Integral).

### Complementary Function (C.F.) from Auxiliary Equation $f(m) = 0$
- **Distinct real roots** $m_1, m_2$: $y_c = c_1 e^{m_1 x} + c_2 e^{m_2 x}$.
- **Equal real roots** $m_1 = m_2 = m$: $y_c = (c_1 + c_2 x)e^{mx}$.
- **Complex conjugate roots** $\alpha \pm i\beta$: $y_c = e^{\alpha x}(c_1 \cos\beta x + c_2 \sin\beta x)$.

### Particular Integral (P.I.) Standard Rules ($y_p = \frac{1}{f(D)}Q(x)$)
- **Case $Q(x) = e^{ax}$:** Replace $D \to a$ if $f(a) \ne 0$. If $f(a) = 0$, $y_p = x \frac{1}{f'(a)} e^{ax}$ (repeat if needed).
- **Case $Q(x) = \sin(ax + b)$ or $\cos(ax + b)$:** Replace $D^2 \to -a^2$ (keeping odd powers of $D$ and rationalizing conjugate if needed).
- **Case $Q(x) = x^n$:** Expand $[f(D)]^{-1}$ as binomial series in ascending powers of $D$ up to $D^n$.
- **Case $Q(x) = e^{ax} V(x)$:** Shift rule: $\frac{1}{f(D)} e^{ax} V(x) = e^{ax} \frac{1}{f(D+a)} V(x)$.

## 2. Cauchy-Euler & Variation of Parameters
- **Cauchy-Euler Homogeneous ODE:** $x^2 y'' + ax y' + by = Q(x)$. Substitute $x = e^t$ ($t = \ln x$); then $x D = \theta$ and $x^2 D^2 = \theta(\theta - 1)$ where $\theta = \frac{d}{dt}$, converting to constant coefficients.
- **Method of Variation of Parameters:** For $y'' + P(x)y' + Q(x)y = R(x)$ with C.F. $c_1 y_1 + c_2 y_2$:
  - Wronskian $W = y_1 y_2' - y_2 y_1' \ne 0$.
  - $y_p = -y_1 \int \frac{y_2 R}{W}\,dx + y_2 \int \frac{y_1 R}{W}\,dx$.

## 3. Partial Differential Equations (PDEs)
Let $p = \frac{\partial z}{\partial x}$, $q = \frac{\partial z}{\partial y}$.
- **Lagrange's First-Order Linear PDE:** $P p + Q q = R$. Auxiliary equations: $\frac{dx}{P} = \frac{dy}{Q} = \frac{dz}{R}$. If $u(x,y,z) = c_1$ and $v(x,y,z) = c_2$ are independent solutions, general solution is $\Phi(u, v) = 0$.
- **1D Wave Equation:** $\frac{\partial^2 u}{\partial t^2} = c^2 \frac{\partial^2 u}{\partial x^2}$ (vibrating string; solved via D'Alembert or separation of variables).
- **1D Heat Equation:** $\frac{\partial u}{\partial t} = c^2 \frac{\partial^2 u}{\partial x^2}$ (thermal conduction).
- **2D Laplace Equation:** $\frac{\partial^2 u}{\partial x^2} + \frac{\partial^2 u}{\partial y^2} = 0$ (steady-state potential/temperature).

## 4. Worked Example
**Problem:** Solve $(D^2 - 5D + 6)y = 0$.
- Auxiliary equation: $m^2 - 5m + 6 = 0 \implies (m - 2)(m - 3) = 0$.
- Roots are $m_1 = 2, m_2 = 3$.
- General solution: **$y = c_1 e^{2x} + c_2 e^{3x}$**.
