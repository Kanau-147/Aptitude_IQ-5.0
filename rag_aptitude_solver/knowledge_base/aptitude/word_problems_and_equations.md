# Algebra Word Problems: Linear Systems, Number Puzzles & Consecutive Integers

## Translating Word Statements into Equations
- **Two-Digit Number ($N = 10x + y$)**:
  - Tens digit $x \in \{1..9\}$, Units digit $y \in \{0..9\}$.
  - Reversed number $N_{\text{rev}} = 10y + x$.
  - $N + N_{\text{rev}} = 11(x + y)$; $N - N_{\text{rev}} = 9(x - y)$.
- **Three-Digit Number ($N = 100h + 10t + u$)**:
  - Hundreds digit $h \in \{1..9\}$, Tens digit $t \in \{0..9\}$, Units digit $u \in \{0..9\}$.
  - Reversed number $N_{\text{rev}} = 100u + 10t + h$.
  - $N - N_{\text{rev}} = 99(h - u)$ (middle digit $t$ cancels out).
- **Consecutive Integers**:
  - Consecutive integers: $x, x+1, x+2$.
  - Consecutive even or odd integers: $x, x+2, x+4$ (if $n$ consecutive odd integers have mean $M$, they sit symmetrically around $M$).

## Classic Placement & NCERT Word Problem Patterns
- **Coins & Currency Notes**: Given total coin count $c_1 + c_2 = T$ and total value $v_1 c_1 + v_2 c_2 = V$, eliminate one variable to find counts.
- **Fraction Numerator/Denominator Shifts**: Write fraction as $\frac{x}{y}$, then form linear equations from $\frac{x + a}{y + b} = \frac{p}{q}$.
- **Fixed Charge + Per-Unit Charge**: Total cost $C = F + r \cdot d$ (e.g., taxi fare, hostel mess charges); subtract two bills $(d_2 - d_1)r = C_2 - C_1$ to get unit rate $r$ first.
- **Excess & Shortage Rule**: If distributing $x$ per person leaves $E$ extra, and giving $y$ per person falls short by $S$, then number of people $= \frac{E + S}{y - x}$.
- **Over-Constrained / Inconsistent Constraints**: Always substitute candidate integer solutions back into **every** stated condition (including remainder/quotient checks like $N = q|x - y| + r$). If no integer digit in $\{0..9\}$ satisfies all conditions simultaneously, report explicitly that the system has no valid integer solution.

## Solved Example 1: Three-Digit Number & Reversal
**Question**: A three-digit number has digit sum 15, hundreds digit twice the units digit, reversed number 396 less than the original, and product of hundreds and tens digits equal to 24. Find the number.
**Steps**:
1. Let $N = 100h + 10t + u$. Reversal condition: $99(h - u) = 396 \implies h - u = 4$.
2. Given $h = 2u$: $2u - u = 4 \implies u = 4$, $h = 8$.
3. Digit product $h \cdot t = 24 \implies 8t = 24 \implies t = 3$.
4. Check sum: $8 + 3 + 4 = 15$ (matches). Original number $= 834$ (check reverse: $834 - 438 = 396$).
**Final Answer**: 834

## Solved Example 2: Fixed + Variable Charge
**Question**: A taxi charges a fixed flag-down fee plus Rs. 12/km. A 10 km ride costs Rs. 145. Find the fixed charge and cost for 18 km.
**Steps**:
1. $F + 10(12) = 145 \implies F = 145 - 120 = 25$.
2. Cost for 18 km $= 25 + 18(12) = 25 + 216 = \text{Rs. } 241$.
**Final Answer**: Rs. 25 and Rs. 241
