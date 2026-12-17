# Engineering PDEs, Separation of Variables & Vector Calculus Integrals

## Partial Differential Equations (Engineering M3/M4)
- **Lagrange's First-Order Linear PDE ($Pp + Qq = R$)**: Form auxiliary equations $\frac{dx}{P} = \frac{dy}{Q} = \frac{dz}{R}$; obtain two independent integrals $u(x,y,z)=c_1, v(x,y,z)=c_2$; general solution $\phi(u, v) = 0$.
- **Charpit's Method / Clairaut PDE**: $z = px + qy + f(p,q)$ has complete integral $z = ax + by + f(a,b)$.
- **Classification of 2nd-Order PDE** $A u_{xx} + B u_{xy} + C u_{yy} + \dots = 0$:
  - $B^2 - 4AC > 0$: **Hyperbolic** (e.g., Wave equation $u_{tt} = c^2 u_{xx}$).
  - $B^2 - 4AC = 0$: **Parabolic** (e.g., 1D Heat equation $u_t = \alpha^2 u_{xx}$).
  - $B^2 - 4AC < 0$: **Elliptic** (e.g., Laplace equation $u_{xx} + u_{yy} = 0$).

## Separation of Variables Solutions
- **1D Heat Equation** ($u_t = c^2 u_{xx}$, $u(0,t)=u(L,t)=0$, $u(x,0)=f(x)$):
  $$u(x,t) = \sum_{n=1}^{\infty} b_n \sin\left(\frac{n\pi x}{L}\right) e^{-(n\pi c/L)^2 t}, \quad b_n = \frac{2}{L}\int_0^L f(x)\sin\left(\frac{n\pi x}{L}\right)dx$$
- **1D Wave Equation** ($u_{tt} = c^2 u_{xx}$, fixed ends at $0, L$, released from rest $u_t(x,0)=0$):
  $$u(x,t) = \sum_{n=1}^{\infty} b_n \sin\left(\frac{n\pi x}{L}\right)\cos\left(\frac{n\pi c t}{L}\right)$$

## Line, Surface and Volume Integrals (Engineering M2/M3)
- **Conservative Field Test**: $\vec{F}$ is conservative iff $\nabla \times \vec{F} = \vec{0}$ (irrotational); then $\vec{F} = \nabla \phi$ and line integral $\int_A^B \vec{F}\cdot d\vec{r} = \phi(B) - \phi(A)$ (path independent, closed loop $= 0$).
- **Green's Theorem (2D)**: $\oint_C (M\,dx + N\,dy) = \iint_R \left(\frac{\partial N}{\partial x} - \frac{\partial M}{\partial y}\right) dA$.
- **Stokes' Theorem**: $\oint_C \vec{F}\cdot d\vec{r} = \iint_S (\nabla \times \vec{F})\cdot \hat{n}\, dS$.
- **Gauss Divergence Theorem**: $\iint_S \vec{F}\cdot \hat{n}\, dS = \iiint_V (\nabla \cdot \vec{F})\, dV$.

## Solved Example: Vector Flux via Divergence Theorem
**Question**: Evaluate the outward flux $\iint_S \vec{F}\cdot\hat{n}\,dS$ of $\vec{F} = (2x, 3y, 4z)$ over a closed sphere of volume $V = 10$.
**Steps**:
1. Compute divergence: $\nabla \cdot \vec{F} = \frac{\partial(2x)}{\partial x} + \frac{\partial(3y)}{\partial y} + \frac{\partial(4z)}{\partial z} = 2 + 3 + 4 = 9$.
2. By Gauss Divergence Theorem: $\text{Flux} = \iiint_V 9\,dV = 9 V = 9 \times 10 = 90$.
**Final Answer**: 90
