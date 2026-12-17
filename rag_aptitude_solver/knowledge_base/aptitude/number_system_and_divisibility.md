# Number System, Divisibility, Remainders, Indices and Logarithms

## Divisibility Rules (2 to 11)
- **By 2:** Last digit is even (0, 2, 4, 6, 8).
- **By 3:** Sum of all digits is divisible by 3.
- **By 4:** Last two digits form a number divisible by 4.
- **By 5:** Last digit is 0 or 5.
- **By 6:** Divisible by both 2 and 3.
- **By 8:** Last three digits form a number divisible by 8.
- **By 9:** Sum of all digits is divisible by 9.
- **By 11:** Difference between sum of digits at odd places and sum of digits at even places is 0 or divisible by 11.

## Factors, Unit Digits & Cyclicity
- If $N = p_1^{a_1} \cdot p_2^{a_2} \cdots p_k^{a_k}$ (prime factorization):
  - **Total Number of Factors:** $(a_1 + 1)(a_2 + 1)\cdots(a_k + 1)$.
  - **Sum of Factors:** $\prod \frac{p_i^{a_i + 1} - 1}{p_i - 1}$.
- **Unit Digit Cyclicity:**
  - Digits `0, 1, 5, 6` always repeat the same unit digit for any positive power.
  - Digits `4, 9` have cycle length 2 (`4^odd -> 4`, `4^even -> 6`; `9^odd -> 9`, `9^even -> 1`).
  - Digits `2, 3, 7, 8` have cycle length 4 (divide exponent by 4; remainder 0 means power 4).

## Remainder Theorems & BODMAS
- **Euclidean Division:** $\text{Dividend} = (\text{Divisor} \times \text{Quotient}) + \text{Remainder}$, where $0 \le R < D$.
- **Modular Arithmetic:** $(a \times b) \bmod m = ((a \bmod m)(b \bmod m)) \bmod m$.
- **Fermat's Little Theorem:** If $p$ is prime and $\gcd(a, p) = 1$, then $a^{p-1} \equiv 1 \pmod p$.
- **BODMAS Order:** Brackets -> Orders (powers/roots) -> Division & Multiplication (left-to-right) -> Addition & Subtraction.

## Surds, Indices and Logarithms
- **Laws of Indices:** $a^m \cdot a^n = a^{m+n}$, $\frac{a^m}{a^n} = a^{m-n}$, $(a^m)^n = a^{mn}$, $a^{-n} = \frac{1}{a^n}$, $a^0 = 1$.
- **Laws of Logarithms ($a > 0, a \ne 1$):**
  - $\log_a(xy) = \log_a x + \log_a y$
  - $\log_a(x/y) = \log_a x - \log_a y$
  - $\log_a(x^k) = k \log_a x$
  - Change of base: $\log_a b = \frac{\log_c b}{\log_c a}$ and $\log_a a = 1$, $\log_a 1 = 0$.

## Solved Examples
- **Example 1 (Unit Digit):** Find the unit digit of $7^{105}$.
  - Cycle of 7 is 4 (`7, 9, 3, 1`). $105 \bmod 4 = 1 \implies 7^1 = 7$. Unit digit is `7`.
- **Example 2 (Number of Factors):** Find total factors of 360.
  - $360 = 2^3 \times 3^2 \times 5^1 \implies (3+1)(2+1)(1+1) = 4 \times 3 \times 2 = 24$ factors.
