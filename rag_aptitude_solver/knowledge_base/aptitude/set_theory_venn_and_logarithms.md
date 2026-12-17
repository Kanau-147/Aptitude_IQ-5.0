# Logarithms, Surds, Indices and Set Theory (Venn Diagrams)

## Surds and Laws of Indices
- **Exponent Laws**: $a^m \cdot a^n = a^{m+n}$, $\frac{a^m}{a^n} = a^{m-n}$, $(a^m)^n = a^{mn}$, $(ab)^n = a^n b^n$, $a^0 = 1$ ($a \ne 0$), $a^{-n} = \frac{1}{a^n}$, $a^{p/q} = \sqrt[q]{a^p}$.
- **Rationalization**: Multiply numerator and denominator by the conjugate ($\sqrt{a} + \sqrt{b} \leftrightarrow \sqrt{a} - \sqrt{b}$), using $(x+y)(x-y) = x^2 - y^2$.
- **Nested Radicals**: $\sqrt{a + b \pm 2\sqrt{ab}} = |\sqrt{a} \pm \sqrt{b}|$.

## Logarithms ($a > 0, a \ne 1, x > 0, y > 0$)
- **Definition**: $\log_a x = y \iff a^y = x$.
- **Core Identities**:
  - Product: $\log_a(xy) = \log_a x + \log_a y$.
  - Quotient: $\log_a\left(\frac{x}{y}\right) = \log_a x - \log_a y$.
  - Power: $\log_a(x^k) = k \log_a x$ and $\log_{a^m}(x^k) = \frac{k}{m}\log_a x$.
  - Change of Base: $\log_a b = \frac{\log_c b}{\log_c a} = \frac{1}{\log_b a}$.
  - Identity: $\log_a 1 = 0$, $\log_a a = 1$, $a^{\log_a x} = x$.
- **Number of Digits in $N$**: $\lfloor \log_{10} N \rfloor + 1$ (e.g., given $\log_{10} 2 \approx 0.3010$, digits in $2^{50} = \lfloor 50 \times 0.3010 \rfloor + 1 = 15 + 1 = 16$).

## Set Theory & Venn Diagrams (2 and 3 Sets)
- **Two Sets**: $n(A \cup B) = n(A) + n(B) - n(A \cap B)$.
  - Exactly one of A or B: $n(A) + n(B) - 2n(A \cap B)$.
  - Neither A nor B: $n(U) - n(A \cup B)$.
- **Three Sets**:
  $$n(A \cup B \cup C) = n(A) + n(B) + n(C) - n(A \cap B) - n(B \cap C) - n(C \cap A) + n(A \cap B \cap C)$$
  - Exactly two sets: $n(A \cap B) + n(B \cap C) + n(C \cap A) - 3n(A \cap B \cap C)$.
  - At least two sets: $n(A \cap B) + n(B \cap C) + n(C \cap A) - 2n(A \cap B \cap C)$.
  - Only A: $n(A) - n(A \cap B) - n(A \cap C) + n(A \cap B \cap C)$.

## Solved Example 1: Logarithm Equation
**Question**: Solve $\log_2(x - 1) + \log_2(x + 1) = 3$ for $x > 1$.
**Steps**:
1. Combine logs: $\log_2((x-1)(x+1)) = 3 \implies x^2 - 1 = 2^3 = 8$.
2. $x^2 = 9 \implies x = 3$ (reject $x = -3$ since argument $x - 1$ must be $> 0$).
**Final Answer**: x = 3

## Solved Example 2: 2-Set Venn Survey
**Question**: In a class of 60 students, 35 play cricket, 25 play football, and 10 play both. How many play neither?
**Steps**:
1. $n(C \cup F) = 35 + 25 - 10 = 50$.
2. Neither $= 60 - 50 = 10$.
**Final Answer**: 10 students
