# 2nd PUC Vector Algebra, 3D Lines/Planes, MVT and Linear Programming

## Mean Value Theorems & Indeterminate Forms
- **Rolle's Theorem**: If $f$ is continuous on $[a,b]$, differentiable on $(a,b)$, and $f(a) = f(b)$, there exists $c \in (a,b)$ with $f'(c) = 0$.
- **Lagrange's Mean Value Theorem (LMVT)**: There exists $c \in (a,b)$ such that $f'(c) = \frac{f(b) - f(a)}{b - a}$.
- **L'Hopital's Rule**: For $\frac{0}{0}$ or $\frac{\infty}{\infty}$, $\lim_{x \to a} \frac{f(x)}{g(x)} = \lim_{x \to a} \frac{f'(x)}{g'(x)}$.

## Vectors & 3D Lines and Planes
- **Projection of $\vec{a}$ on $\vec{b}$**: $\frac{\vec{a} \cdot \vec{b}}{|\vec{b}|}$.
- **Scalar Triple Product (Box Product)**: $[\vec{a}\;\vec{b}\;\vec{c}] = \vec{a} \cdot (\vec{b} \times \vec{c}) = \det\begin{pmatrix} a_1 & a_2 & a_3 \\ b_1 & b_2 & b_3 \\ c_1 & c_2 & c_3 \end{pmatrix}$. Coplanar iff $[\vec{a}\;\vec{b}\;\vec{c}] = 0$; parallelepiped volume $= |[\vec{a}\;\vec{b}\;\vec{c}]|$.
- **Equation of a 3D Line** passing through $\vec{a}$ parallel to $\vec{b}$: $\vec{r} = \vec{a} + \lambda\vec{b}$ (Cartesian: $\frac{x - x_1}{a} = \frac{y - y_1}{b} = \frac{z - z_1}{c}$).
- **Shortest Distance Between Skew Lines** $\vec{r} = \vec{a}_1 + \lambda\vec{b}_1$ and $\vec{r} = \vec{a}_2 + \mu\vec{b}_2$:
  $$d = \left|\frac{(\vec{a}_2 - \vec{a}_1) \cdot (\vec{b}_1 \times \vec{b}_2)}{|\vec{b}_1 \times \vec{b}_2|}\right|$$
- **Plane Equation & Distance**: Plane $ax + by + cz = d$ has normal $\vec{n} = (a,b,c)$. Distance from $(x_0, y_0, z_0)$ to plane $ax + by + cz + d = 0$ is $\frac{|ax_0 + by_0 + cz_0 + d|}{\sqrt{a^2 + b^2 + c^2}}$.

## Homogeneous Differential Equations & Bernoulli Form
- **Homogeneous DE**: $\frac{dy}{dx} = f\left(\frac{y}{x}\right)$ -> substitute $y = vx \implies \frac{dy}{dx} = v + x\frac{dv}{dx}$ and separate variables.
- **Bernoulli DE**: $\frac{dy}{dx} + Py = Qy^n$ -> divide by $y^n$ and substitute $z = y^{1-n}$ to reduce to a linear DE.

## Solved Example: Distance from Point to Plane & LMVT
**Question**: Find the perpendicular distance from $(2, -1, 3)$ to the plane $2x - 2y + z - 5 = 0$.
**Steps**:
1. Distance $= \frac{|2(2) - 2(-1) + 1(3) - 5|}{\sqrt{2^2 + (-2)^2 + 1^2}} = \frac{|4 + 2 + 3 - 5|}{\sqrt{9}} = \frac{4}{3}$.
**Final Answer**: 4/3 units
