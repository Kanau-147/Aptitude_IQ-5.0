# Engineering Multivariable & Vector Calculus

## 1. Partial Derivatives & Euler's Theorem
- For $z = f(x, y)$, partial derivatives are $f_x = \frac{\partial z}{\partial x}$ (holding $y$ constant) and $f_y = \frac{\partial z}{\partial y}$ (holding $x$ constant).
- **Total Differential:** $dz = \frac{\partial z}{\partial x}dx + \frac{\partial z}{\partial y}dy$.
- **Euler's Theorem on Homogeneous Functions:** If $u(tx, ty) = t^n u(x, y)$ (homogeneous of degree $n$), then:
  - $x\frac{\partial u}{\partial x} + y\frac{\partial u}{\partial y} = n u$
  - $x^2\frac{\partial^2 u}{\partial x^2} + 2xy\frac{\partial^2 u}{\partial x\partial y} + y^2\frac{\partial^2 u}{\partial y^2} = n(n - 1)u$

## 2. Jacobians, Taylor Series & Extrema of Two Variables
- **Jacobian of $(u, v)$ with respect to $(x, y)$:**
  $$J = \frac{\partial(u, v)}{\partial(x, y)} = \begin{vmatrix} u_x & u_y \\ v_x & v_y \end{vmatrix}$$
  Key property: $J \cdot J' = 1$, where $J' = \frac{\partial(x, y)}{\partial(u, v)}$. In polar coordinates ($x = r\cos\theta, y = r\sin\theta$), $J = r$.
- **Maxima & Minima of $f(x, y)$:** Find stationary points from $p = f_x = 0, q = f_y = 0$. Let $r = f_{xx}, s = f_{xy}, t = f_{yy}$:
  - If $rt - s^2 > 0$ and $r < 0$: **Local Maximum**.
  - If $rt - s^2 > 0$ and $r > 0$: **Local Minimum**.
  - If $rt - s^2 < 0$: **Saddle Point** (no extremum).
  - If $rt - s^2 = 0$: Test inconclusive; inspect higher terms.
- **Lagrange Multipliers:** To optimize $f(x, y, z)$ subject to $g(x, y, z) = c$, solve $\nabla f = \lambda \nabla g$ and $g = c$.

## 3. Multiple Integrals
- **Double Integral (Cartesian):** $\iint_R f(x,y)\,dx\,dy$ computes area (when $f = 1$) or volume under surface $z = f(x, y)$.
- **Polar Conversion:** Replace $dx\,dy$ with $r\,dr\,d\theta$.
- **Triple Integral (Spherical / Cylindrical):** Cylindrical $dV = r\,dz\,dr\,d\theta$; Spherical $dV = \rho^2\sin\phi\,d\rho\,d\phi\,d\theta$.

## 4. Vector Differential Calculus (Grad, Div, Curl)
- **Del Operator:** $\nabla = \hat{i}\frac{\partial}{\partial x} + \hat{j}\frac{\partial}{\partial y} + \hat{k}\frac{\partial}{\partial z}$.
- **Gradient ($\nabla \phi$):** Vector normal to level surface $\phi(x,y,z) = c$ pointing in direction of steepest ascent.
  - **Directional Derivative** of $\phi$ along vector $\vec{a}$: $D_{\hat{a}}\phi = \nabla \phi \cdot \frac{\vec{a}}{|\vec{a}|}$.
- **Divergence ($\nabla \cdot \vec{F}$):** Scalar measuring outward flux density; $\vec{F}$ is **solenoidal** iff $\nabla \cdot \vec{F} = 0$.
- **Curl ($\nabla \times \vec{F}$):** Vector measuring rotation; $\vec{F}$ is **irrotational / conservative** iff $\nabla \times \vec{F} = \vec{0}$ (then $\vec{F} = \nabla \phi$).

## 5. Vector Integral Theorems
- **Green's Theorem (2D Plane):** $\oint_C (M\,dx + N\,dy) = \iint_R \left(\frac{\partial N}{\partial x} - \frac{\partial M}{\partial y}\right)dx\,dy$.
- **Stokes' Theorem (Surface to Boundary Curve):** $\oint_C \vec{F} \cdot d\vec{r} = \iint_S (\nabla \times \vec{F}) \cdot \hat{n}\,dS$.
- **Gauss' Divergence Theorem (Closed Surface to Volume):** $\iint_S \vec{F} \cdot \hat{n}\,dS = \iiint_V (\nabla \cdot \vec{F})\,dV$.

## 6. Worked Example
**Problem:** Find the directional derivative of $\phi = x^2 y + y z^2$ at $(1, 2, 1)$ in the direction of $\vec{a} = 2\hat{i} + \hat{j} + 2\hat{k}$.
- $\nabla \phi = (2xy)\hat{i} + (x^2 + z^2)\hat{j} + (2yz)\hat{k}$.
- At $(1, 2, 1)$: $\nabla \phi = 4\hat{i} + 2\hat{j} + 4\hat{k}$.
- $|\vec{a}| = \sqrt{2^2 + 1^2 + 2^2} = \sqrt{9} = 3$.
- Directional derivative $= \frac{(4)(2) + (2)(1) + (4)(2)}{3} = \frac{8 + 2 + 8}{3} = \frac{18}{3} = 6$.
