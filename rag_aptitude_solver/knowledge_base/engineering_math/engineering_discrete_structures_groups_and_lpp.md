# Engineering Graph Theory, Groups, Rings & Linear Programming (OR)

## Graph Theory & Trees (Engineering Discrete Math)
- **Handshaking Lemma**: $\sum_{v \in V} \deg(v) = 2|E|$ (number of odd-degree vertices is always even).
- **Trees**: A connected acyclic graph with $n$ vertices always has exact edge count $|E| = n - 1$. Minimum leaves $\ge 2$ for $n \ge 2$.
- **Cayley's Formula**: Number of labeled trees on $n$ vertices $= n^{n - 2}$.
- **Minimum Spanning Tree (MST)**: Greedy algorithms **Kruskal's** (sort edges by weight, avoid cycles via Union-Find) and **Prim's** (grow tree from vertex) both yield weight sum of $n - 1$ edges connecting all $n$ vertices.
- **Shortest Path**: **Dijkstra's Algorithm** finds single-source shortest paths for graphs with **non-negative** edge weights.
- **Planar Graphs & Chromatic Number**:
  - Euler's formula: $V - E + F = 2$ (for $k$ components: $V - E + F = k + 1$).
  - Simple planar graph bounds ($V \ge 3$): $E \le 3V - 6$ (and $E \le 2V - 4$ if triangle-free/bipartite).
  - Bipartite graphs are 2-colorable ($\chi = 2$) iff they contain **no odd-length cycle**. $K_n$ has $\chi = n$; any planar graph requires $\chi \le 4$.

## Algebraic Structures: Groups, Subgroups & Rings
- **Group $(G, *)$ Axioms**: Closure, Associativity, Identity $e$ ($a * e = e * a = a$), and Inverse $a^{-1}$ for every $a \in G$. (Abelian if also commutative $a * b = b * a$.)
- **Order of Element & Group**: Order $|G|$ is cardinality; order of element $a$ is smallest $k \ge 1$ with $a^k = e$.
- **Lagrange's Theorem**: For any finite group $G$ and subgroup $H \le G$, $|H|$ **divides** $|G|$ (and order of every element divides $|G|$). Every group of prime order $p$ is cyclic and abelian.
- **Homomorphism & Kernel**: $f(a * b) = f(a) \cdot f(b)$; $\ker(f) = \{x \in G : f(x) = e'\}$ is always a normal subgroup.
- **Ring $(R, +, \cdot)$ & Field**: $(R, +)$ is abelian group, $(R, \cdot)$ is associative semigroup, multiplication distributes over addition. A **Field** is a commutative ring with unity where every non-zero element has a multiplicative inverse (e.g. $\mathbb{Z}_p$ for prime $p$).

## Linear Programming, Simplex & Transportation (Operations Research)
- **Simplex Method (Standard Maximization $\max Z = c^T x$, $Ax \le b, x \ge 0$)**:
  - Introduce non-negative slack variables $s_i \ge 0$ to convert $\le$ constraints to $=$.
  - Entering variable = most negative $(Z_j - C_j)$ in objective row; leaving variable = minimum non-negative ratio $\frac{b_i}{a_{ik}}$ ($a_{ik} > 0$). Optimal when all $Z_j - C_j \ge 0$.
- **Duality**: Primal maximization with $m$ constraints and $n$ variables has Dual minimization with $n$ constraints and $m$ variables; at optimality $\max Z_{\text{primal}} = \min W_{\text{dual}}$.
- **Transportation Initial BFS**: Compare **North-West Corner Rule**, **Least Cost Method**, and **Vogel's Approximation Method (VAM)** (highest row/column penalty difference; closest to optimum). Non-degenerate BFS has $m + n - 1$ allocated cells.

## Solved Example: Lagrange's Theorem & Planar Graph Bound
**Question**: A finite group $G$ has order 28. Can $G$ have a subgroup of order 6? Also, check if $K_5$ ($V=5, E=10$) is planar.
**Steps**:
1. By Lagrange's Theorem, subgroup order must divide $|G| = 28$. Since $28 / 6$ is not an integer, **no subgroup of order 6 exists**.
2. Planar bound $E \le 3V - 6$: for $V = 5$, max edges $= 3(5) - 6 = 9 < 10$. Thus **$K_5$ is non-planar**.
**Final Answer**: No subgroup of order 6; K5 is non-planar
