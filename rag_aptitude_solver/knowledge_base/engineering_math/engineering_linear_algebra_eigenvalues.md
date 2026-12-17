# Engineering Linear Algebra, Matrices & Eigenvalues

## 1. Rank of a Matrix & Row-Echelon Form
- **Rank $\rho(A)$:** Number of non-zero rows in row-echelon form (equivalently, highest order of non-zero minor).
- For an $m \times n$ matrix $A$, $\rho(A) \le \min(m, n)$.
- Elementary row operations preserve matrix rank and the solution set of $AX = B$.
- **Rank-Nullity Theorem:** For an $m \times n$ matrix $A$, $\text{rank}(A) + \text{nullity}(A) = n$, where nullity is the dimension of the null space ($AX = 0$).

## 2. Consistency of Linear Systems ($AX = B$)
For a non-homogeneous system $AX = B$ in $n$ unknowns with augmented matrix $[A \mid B]$:
- If $\rho(A) \ne \rho([A \mid B])$: **Inconsistent** (no solution).
- If $\rho(A) = \rho([A \mid B]) = n$: **Consistent with unique solution**.
- If $\rho(A) = \rho([A \mid B]) = r < n$: **Consistent with infinitely many solutions**, having $n - r$ free parameters.
- For homogeneous systems $AX = 0$: always consistent; trivial solution $X = 0$ only if $\rho(A) = n$, non-trivial solutions exist if $\rho(A) < n$ (for square $A$, $\det(A) = 0$).

## 3. Eigenvalues & Eigenvectors
- **Characteristic Equation:** $\det(A - \lambda I) = 0$. Roots $\lambda_1, \lambda_2, \dots, \lambda_n$ are the eigenvalues of square matrix $A$.
- **Eigenvector:** Non-zero vector $X$ satisfying $(A - \lambda I)X = 0$ ($AX = \lambda X$).
- **Key Properties:**
  - Sum of eigenvalues = $\text{Trace}(A) = \sum a_{ii}$.
  - Product of eigenvalues = $\det(A)$.
  - If $\lambda$ is an eigenvalue of $A$, then $k\lambda$ is an eigenvalue of $kA$, $\lambda^m$ is an eigenvalue of $A^m$, and $1/\lambda$ is an eigenvalue of $A^{-1}$ (when $\det(A) \ne 0$).
  - Eigenvalues of Hermitian / real symmetric matrices are always real; eigenvectors corresponding to distinct eigenvalues of a symmetric matrix are orthogonal.
  - Eigenvalues of a triangular or diagonal matrix are simply its main diagonal entries.

## 4. Cayley-Hamilton Theorem & Diagonalization
- **Cayley-Hamilton Theorem:** Every square matrix satisfies its own characteristic equation. Used to compute $A^{-1}$ and higher powers $A^k$ without direct matrix inversion.
  - Example ($2 \times 2$): If $\lambda^2 - \text{tr}(A)\lambda + \det(A) = 0$, then $A^2 - \text{tr}(A)A + \det(A)I = 0$, so $A^{-1} = \frac{1}{\det(A)}(\text{tr}(A)I - A)$.
- **Diagonalization:** $P^{-1}AP = D$ (where columns of $P$ are $n$ linearly independent eigenvectors and $D = \text{diag}(\lambda_1, \dots, \lambda_n)$), enabling $A^k = P D^k P^{-1}$.

## 5. Worked Example
**Problem:** Find the eigenvalues of $A = \begin{bmatrix} 4 & 1 \\ 2 & 3 \end{bmatrix}$.
- **Method:** Trace $= 4 + 3 = 7$, Determinant $= 4(3) - 1(2) = 10$.
- Characteristic equation: $\lambda^2 - 7\lambda + 10 = 0 \implies (\lambda - 5)(\lambda - 2) = 0$.
- Eigenvalues are **$\lambda = 5$ and $\lambda = 2$** (Check: $5 + 2 = 7$ trace, $5 \times 2 = 10$ determinant).
