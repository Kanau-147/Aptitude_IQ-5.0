# Engineering Discrete Mathematics & Probability Distributions

## 1. Propositional Logic & Relations
- **Logical Connectives:** Negation ($\neg p$), Conjunction ($p \land q$), Disjunction ($p \lor q$), Implication ($p \to q \equiv \neg p \lor q$), Biconditional ($p \leftrightarrow q$).
- **Contrapositive vs Converse:** Contrapositive of $p \to q$ is $\neg q \to \neg p$ (logically equivalent to $p \to q$).
- **Equivalence Laws:** De Morgan's Laws: $\neg(p \lor q) \equiv \neg p \land \neg q$; $\neg(p \land q) \equiv \neg p \lor \neg q$.
- **Tautology / Contradiction:** Always True / Always False across all truth assignments.
- **Equivalence Relation:** Reflexive, Symmetric, and Transitive (partitions a set into equivalence classes).
- **Partial Order (Poset):** Reflexive, Antisymmetric, and Transitive (visualized via Hasse Diagrams).

## 2. Counting, Recurrences & Graph Theory
- **Pigeonhole Principle:** If $n + 1$ objects are placed into $n$ boxes, at least one box contains $\ge 2$ objects.
- **Recurrence Relations (Constant Coefficient Homogeneous):** For $a_n + c_1 a_{n-1} + c_2 a_{n-2} = 0$, solve characteristic $r^2 + c_1 r + c_2 = 0$; roots give $a_n = A r_1^n + B r_2^n$ (or $(A + Bn)r^n$ if repeated).
- **Handshaking Lemma:** Sum of all vertex degrees in an undirected graph equals $2|E|$ (so the number of odd-degree vertices is always even).
- **Euler's Planar Graph Formula:** For any connected planar graph, $V - E + F = 2$.
- **Eulerian Circuit vs Path:** Connected graph has an Euler circuit iff every vertex has even degree; Euler path iff it has 0 or 2 odd-degree vertices.

## 3. Random Variables & Probability Distributions
- **Expected Value & Variance:**
  - Discrete: $E[X] = \sum x_i p_i$; Continuous: $E[X] = \int_{-\infty}^\infty x f(x)\,dx$.
  - $\text{Var}(X) = E[X^2] - (E[X])^2$; $\text{SD}(X) = \sqrt{\text{Var}(X)}$.
  - Linearity: $E[aX + b] = aE[X] + b$; $\text{Var}(aX + b) = a^2\text{Var}(X)$.
- **Binomial Distribution $B(n, p)$:** $P(X = k) = \binom{n}{k} p^k (1 - p)^{n - k}$; Mean $= np$, Variance $= np(1 - p)$.
- **Poisson Distribution ($\lambda$):** Rare-event limit of Binomial: $P(X = k) = \frac{e^{-\lambda}\lambda^k}{k!}$; Mean $= \lambda$, Variance $= \lambda$.
- **Normal Distribution $N(\mu, \sigma^2)$:** Symmetric bell curve; standardize via $Z = \frac{X - \mu}{\sigma}$. Approximately $68.2\%$ lies in $\mu \pm \sigma$ and $95.4\%$ in $\mu \pm 2\sigma$.

## 4. Worked Example
**Problem:** A random variable $X$ follows a Poisson distribution with mean $\lambda = 2$. Find the variance and $P(X = 0)$ in terms of $e$.
- For Poisson($\lambda$), Mean $=$ Variance $= 2$.
- $P(X = 0) = \frac{e^{-2} \cdot 2^0}{0!} = \mathbf{e^{-2}} \approx 0.1353$.
