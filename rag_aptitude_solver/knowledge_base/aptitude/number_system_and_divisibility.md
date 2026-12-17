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

## Remainder Theorems, Factorials, Euler Totient & Repeating Decimals
- **Euclidean Division:** $\text{Dividend} = (\text{Divisor} \times \text{Quotient}) + \text{Remainder}$, where $0 \le R < D$.
- **Modular Arithmetic:** $(a \times b) \bmod m = ((a \bmod m)(b \bmod m)) \bmod m$. Negative remainder shortcut: $-1 \equiv m - 1 \pmod m$.
- **Fermat's Little Theorem:** If $p$ is prime and $\gcd(a, p) = 1$, then $a^{p-1} \equiv 1 \pmod p$.
- **Euler's Totient Function $\phi(N)$**: For $N = p_1^{a_1} p_2^{a_2}\cdots$, $\phi(N) = N\left(1 - \frac{1}{p_1}\right)\left(1 - \frac{1}{p_2}\right)\cdots$. If $\gcd(a, N) = 1$, then $a^{\phi(N)} \equiv 1 \pmod N$.
- **Highest Power of Prime $p$ in $n!$ (Legendre's Formula)**: $\sum_{k=1}^{\infty} \left\lfloor \frac{n}{p^k} \right\rfloor$. Trailing zeroes in $n!$ equals highest power of $5$ in $n!$.
- **Recurring Decimals to Fractions**: Pure $0.\overline{ab} = \frac{ab}{99}$; mixed $0.a\overline{bc} = \frac{abc - a}{990}$ (one `9` per repeating digit, one `0` per non-repeating digit).
- **BODMAS Order:** Brackets -> Orders (powers/roots) -> Division & Multiplication (left-to-right) -> Addition & Subtraction.

## Surds, Indices and Logarithms
- **Laws of Indices:** $a^m \cdot a^n = a^{m+n}$, $\frac{a^m}{a^n} = a^{m-n}$, $(a^m)^n = a^{mn}$, $a^{-n} = \frac{1}{a^n}$, $a^0 = 1$.
- **Laws of Logarithms ($a > 0, a \ne 1$):**
  - $\log_a(xy) = \log_a x + \log_a y$
  - $\log_a(x/y) = \log_a x - \log_a y$
  - $\log_a(x^k) = k \log_a x$
  - Change of base: $\log_a b = \frac{\log_c b}{\log_c a}$ and $\log_a a = 1$, $\log_a 1 = 0$.

## Two-Digit & Three-Digit Place-Value and Digit-Reversal Problems
- **Two-Digit Number**: If the tens digit is $x$ ($1 \le x \le 9$) and units digit is $y$ ($0 \le y \le 9$):
  - Original number $N = 10x + y$; Reversed number $N_{\text{rev}} = 10y + x$.
  - Sum of number and its reverse: $N + N_{\text{rev}} = 11(x + y)$.
  - Difference between number and its reverse: $N - N_{\text{rev}} = 9(x - y)$.
  - Combining with Euclidean Division: If $N$ divided by $|x - y|$ gives quotient $q$ and remainder $r$, set up $10x + y = q|x - y| + r$ alongside $x + y = S$.
- **Three-Digit Number**: If hundreds digit is $h$ ($1 \le h \le 9$), tens digit is $t$, units digit is $u$:
  - Original number $N = 100h + 10t + u$; Reversed number $N_{\text{rev}} = 100u + 10t + h$.
  - Difference when digits are reversed: $N - N_{\text{rev}} = 99(h - u)$ (the tens digit $t$ cancels out!).
  - Solve simultaneously using digit sum ($h + t + u$), digit ratios/products ($h = k u$, $h \cdot t = P$), and single-digit bounds ($0 \le t, u \le 9$, $1 \le h \le 9$).

  - **Consistency Check**: Every digit must be an integer in $0 \dots 9$ (with leading digit $\ge 1$). If solving simultaneous conditions yields a fraction or fails a remaining condition, state explicitly that no integer satisfies all constraints simultaneously.

## Solved Examples
- **Example 1 (Unit Digit):** Find the unit digit of $7^{105}$.
  - Cycle of 7 is 4 (`7, 9, 3, 1`). $105 \bmod 4 = 1 \implies 7^1 = 7$. Unit digit is `7`.
- **Example 2 (Number of Factors):** Find total factors of 360.
  - $360 = 2^3 \times 3^2 \times 5^1 \implies (3+1)(2+1)(1+1) = 4 \times 3 \times 2 = 24$ factors.
- **Example 3 (Three-Digit Reversal):** A 3-digit number has digit sum 15, $h = 2u$, $N - N_{\text{rev}} = 396$, and $h \cdot t = 24$.
  - $99(h - u) = 396 \implies h - u = 4$. With $h = 2u$, $u = 4$ and $h = 8$. Then $t = 24/8 = 3$ (check sum: $8 + 3 + 4 = 15$). Original number $= 834$.
- **Example 4 (Two-Digit Reversal):** A 2-digit number has digit sum $x + y = 9$ and decreases by $27$ when its digits are reversed ($10x + y - (10y + x) = 27$).
  - $9(x - y) = 27 \implies x - y = 3$. Adding $x + y = 9$ gives $2x = 12 \implies x = 6, y = 3$. Original number $= 63$ (check: $63 - 36 = 27$).
