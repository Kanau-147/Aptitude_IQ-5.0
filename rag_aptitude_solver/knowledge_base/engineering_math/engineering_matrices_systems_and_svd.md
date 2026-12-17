# Engineering Linear Systems, Vector Spaces, LU & Gram-Schmidt

## Systems of Linear Equations & Consistency (Rouché-Capelli)
- For $AX = B$ ($m \times n$ matrix $A$, augmented $[A \mid B]$):
  - **Consistent** iff $\operatorname{rank}(A) = \operatorname{rank}([A \mid B])$.
  - **Unique solution** iff $\operatorname{rank}(A) = \operatorname{rank}([A \mid B]) = n$.
  - **Infinite solutions** iff $\operatorname{rank}(A) = \operatorname{rank}([A \mid B]) = r < n$ (with $n - r$ free parameters).
  - **Inconsistent (No solution)** iff $\operatorname{rank}(A) < \operatorname{rank}([A \mid B])$.
- **Homogeneous System $AX = 0$**: Always consistent ($X = 0$ trivial solution). Non-trivial solutions exist iff $\operatorname{rank}(A) < n$ (or $\det(A) = 0$ for square $A$).
- **LU Decomposition (Doolittle's Method)**: Factor $A = L U$ where $L$ is unit lower triangular and $U$ is upper triangular; solve $LY = B$ (forward substitution) then $UX = Y$ (backward substitution).

## Vector Spaces, Basis, Dimension & Linear Transformations
- **Linear Independence**: Vectors $\{v_1, \dots, v_k\}$ are linearly independent iff $c_1 v_1 + \dots + c_k v_k = 0 \implies c_1 = \dots = c_k = 0$ (square matrix determinant $\ne 0$).
- **Rank-Nullity Theorem**: For linear map $T: V \to W$ or $m \times n$ matrix $A$:
  $$\operatorname{rank}(A) + \operatorname{nullity}(A) = n \quad (\dim(\text{Col } A) + \dim(\text{Null } A) = n)$$
- **Inner Product & Cauchy-Schwarz**: $|\langle u, v \rangle| \le \|u\|\|v\|$; orthogonal iff $\langle u, v \rangle = 0$.

## Gram-Schmidt Orthogonalization & SVD Basics
- Given linearly independent vectors $\{v_1, v_2, \dots\}$:
  $$u_1 = v_1, \quad u_2 = v_2 - \frac{\langle v_2, u_1 \rangle}{\langle u_1, u_1 \rangle} u_1, \quad u_3 = v_3 - \frac{\langle v_3, u_1 \rangle}{\langle u_1, u_1 \rangle} u_1 - \frac{\langle v_3, u_2 \rangle}{\langle u_2, u_2 \rangle} u_2$$
  Normalize each $e_i = \frac{u_i}{\|u_i\|}$ to form an orthonormal basis ($Q^T Q = I$).
- **Singular Value Decomposition (SVD)**: Any real $m \times n$ matrix factors as $A = U \Sigma V^T$, where singular values $\sigma_i = \sqrt{\lambda_i(A^T A)}$.

## Solved Example: Consistency & Gram-Schmidt
**Question**: Apply one Gram-Schmidt step to $v_1 = (1, 1, 0)$ and $v_2 = (1, 0, 1)$ to find $u_2$.
**Steps**:
1. $u_1 = (1, 1, 0)$, $\langle u_1, u_1 \rangle = 1^2 + 1^2 + 0^2 = 2$, $\langle v_2, u_1 \rangle = 1(1) + 0(1) + 1(0) = 1$.
2. $u_2 = (1, 0, 1) - \frac{1}{2}(1, 1, 0) = \left(\frac{1}{2}, -\frac{1}{2}, 1\right)$.
**Final Answer**: (1/2, -1/2, 1)
