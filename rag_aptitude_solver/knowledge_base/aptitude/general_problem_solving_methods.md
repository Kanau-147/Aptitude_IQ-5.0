# Universal Problem-Solving Strategies & Alternative Methods

## 1. Multiple Ways to Solve Any Aptitude or Math Problem
1. **Direct Algebraic Setup (Textbook Method):** Assign clear variables ($x, y, z$), translate every sentence into equations, solve via substitution, elimination, or Cramer's rule, and check all constraints.
2. **Assumed-Base / LCM Scaling Shortcut:** Replace unknown totals or fractions with convenient integers:
   - Use $100$ for percentage, profit-loss, and successive-change questions.
   - Use $\text{LCM}$ of individual times/denominators for Time & Work, Pipes & Cisterns, and harmonic-mean Average Speed questions.
   - Use $k$-multiples ($ax, bx$) for Ratio, Ages, and Partnership questions.
3. **Option Elimination & Back-Substitution:** Test middle MCQ options against the simplest condition first (divisibility, digit sum, parity, sign, or inequality bound) to eliminate 3 choices without solving full equations.
4. **Complementary Counting ("Total minus Unwanted"):** When asked for "at least one", "not all", or "at least two", compute $1 - P(\text{none})$ or $\text{Total Ways} - \text{Restricted Ways}$.
5. **Unit-Fraction & Percentage Equivalence:** Convert percentages mentally to exact fractions: $50\%=\frac{1}{2}$, $33\frac{1}{3}\%=\frac{1}{3}$, $25\%=\frac{1}{4}$, $20\%=\frac{1}{5}$, $16\frac{2}{3}\%=\frac{1}{6}$, $14\frac{2}{7}\%=\frac{1}{7}$, $12.5\%=\frac{1}{8}$, $11\frac{1}{9}\%=\frac{1}{9}$, $9\frac{1}{11}\%=\frac{1}{11}$, $8\frac{1}{3}\%=\frac{1}{12}$.
6. **Symmetry, Parity & Modular Check:** Check last digits (unit digit cycles), digital roots ($\bmod 9$), or even/odd parity to verify or filter answers immediately.
7. **Bounding, Approximation & Sanity Checks:**
   - Combined work time must be strictly less than the fastest individual worker's time.
   - Average speed lies strictly between $\min(v)$ and $\max(v)$, and for equal distances equals $\text{HM} < \text{AM}$.
   - Compound Interest $> $ Simple Interest for $T > 1$ year; Profit % on CP $> $ Profit % on SP; Probability always satisfies $0 \le P \le 1$.

## 2. Handling Multi-Part, Under-Specified, or Inconsistent Problems
- **Multi-Part / Composite Questions:** Decompose into independent sub-tasks. Solve every sub-part that has complete numerical data (probability, binomial yield, LCM/HCF alignment, duty cycle rate formula).
- **Missing Parameter (Algebraic Answer):** If a rate or base quantity is omitted (e.g., unknown production rates $r_A, r_B, r_C$), derive the exact symbolic expression in terms of those parameters and state clearly which parameter must be supplied for a numerical value.
- **Over-Constrained / Inconsistent Constraints:** Always solve the core system first, then verify against any extra condition (such as remainder, integer-digit bounds $0\dots 9$, or sign constraints). If no integer or real value satisfies all conditions simultaneously, state the exact derived candidate or contradiction transparently without inventing data.

## 3. Universal Mathematical Identities Quick Check
- **Division Algorithm:** $\text{Dividend} = \text{Divisor} \times \text{Quotient} + \text{Remainder}$, where $0 \le \text{Remainder} < |\text{Divisor}|$.
- **Place-Value Representation:** 2-digit number $= 10x + y$ (reversed: $10y + x$, difference $= 9|x - y|$, sum $= 11(x + y)$); 3-digit number $= 100h + 10t + u$ (reversed: $100u + 10t + h$, difference $= 99|h - u|$).
- **Algebraic Identities:** $(a\pm b)^2 = a^2 \pm 2ab + b^2$; $a^2 - b^2 = (a-b)(a+b)$; $(a+b)^3 = a^3 + b^3 + 3ab(a+b)$; $a^3 \pm b^3 = (a\pm b)(a^2 \mp ab + b^2)$; $a^3+b^3+c^3-3abc = (a+b+c)(a^2+b^2+c^2-ab-bc-ca)$.
- **Summation Formulas:** $\sum_{k=1}^{n} k = \frac{n(n+1)}{2}$; $\sum_{k=1}^{n} k^2 = \frac{n(n+1)(2n+1)}{6}$; $\sum_{k=1}^{n} k^3 = \left[\frac{n(n+1)}{2}\right]^2$.
- **Combinatorial & Binomial Check:** ${}^nC_r = {}^nC_{n-r}$; ${}^nC_r = \frac{{}^nP_r}{r!}$; $\binom{n}{0}+\binom{n}{1}+\dots+\binom{n}{n}=2^n$.
