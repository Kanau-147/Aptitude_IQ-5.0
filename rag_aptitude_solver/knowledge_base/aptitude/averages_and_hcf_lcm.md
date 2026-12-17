# Averages, HCF and LCM

## Averages & Weighted Mean Formulas
- **Arithmetic Mean**: $\text{Average} = \frac{\text{Sum of observations}}{\text{Number of observations}}$, $\text{Sum} = \text{Average} \times \text{Count}$.
- **Average of $n$ consecutive integers / Arithmetic Progression**: $\frac{\text{First} + \text{Last}}{2}$ (or the middle term when $n$ is odd).
- **Weighted Average**: $\bar{x}_w = \frac{n_1 \bar{x}_1 + n_2 \bar{x}_2}{n_1 + n_2}$.
- **Replacement / Correction Rule**: New Sum $= \text{Old Sum} - \text{Removed Item} + \text{Added Item}$.
- **Average of Squares & Cubes**: Sum of first $n$ naturals $= \frac{n(n+1)}{2}$, squares $= \frac{n(n+1)(2n+1)}{6}$, cubes $= \left[\frac{n(n+1)}{2}\right]^2$.

## HCF (GCD) and LCM Formulas
- **Prime Factorization Method (Any Number of Integers, e.g., $a, b, c$)**:
  - **HCF (Greatest Common Divisor)**: Multiply each **common prime factor** raised to its **smallest** exponent.
  - **LCM (Least Common Multiple)**: Multiply **every distinct prime factor** present in any number raised to its **highest** exponent.
- **Product Property (2 positive integers only)**: $\text{HCF}(a,b) \times \text{LCM}(a,b) = a \times b$. (Does NOT hold directly for 3 numbers.)
- **HCF of Fractions**: $\frac{\text{HCF of numerators}}{\text{LCM of denominators}}$.
- **LCM of Fractions**: $\frac{\text{LCM of numerators}}{\text{HCF of denominators}}$.

## Periodic Production Cycles, Synchronization & Remainder Problems
- **Cycle Synchronization via LCM**: Whenever recurring events, factory machines, shifts, bells, traffic lights, or circular-track runners repeat every $t_1, t_2, t_3$ units of time, they return to their starting alignment simultaneously every $\text{LCM}(t_1, t_2, t_3)$ units of time.
  - For example, cycles or rates of $12, 15, 20$: $12 = 2^2 \cdot 3$, $15 = 3 \cdot 5$, $20 = 2^2 \cdot 5 \implies \text{LCM}(12, 15, 20) = 2^2 \cdot 3 \cdot 5 = 60$. Every $60$ units of time/output acts as a complete joint production super-cycle where each individual cycle executes an integer number of full repetitions ($60/12=5$, $60/15=4$, $60/20=3$).
- **Least Number Leaving Same Remainder $r$** when divided by $a, b, c$: $\text{LCM}(a, b, c) + r$.
- **Least Number Leaving Constant Difference $k = (a - r_1) = (b - r_2) = (c - r_3)$**: $\text{LCM}(a, b, c) - k$.
- **Greatest Number Dividing $a, b, c$ Leaving Remainders $r_1, r_2, r_3$**: $\text{HCF}(a - r_1, b - r_2, c - r_3)$.

## Solved Example 1: LCM of 3 Numbers & Production Cycle Alignment
**Question**: Determine the LCM of 12, 15, and 20 and explain how it identifies production cycle alignment.
**Steps**:
1. Prime factorize: $12 = 2^2 \times 3$, $15 = 3 \times 5$, $20 = 2^2 \times 5$.
2. Highest powers of all primes present: $2^2 \times 3^1 \times 5^1 = 4 \times 3 \times 5 = 60$.
3. Every $60$ time units (or output units), all three machines complete whole-number multiples of their respective cycles ($5$, $4$, and $3$ cycles) and synchronize simultaneously.
**Final Answer**: 60

## Solved Example 2: Averages Replacement
**Question**: The average of 5 numbers is 24. If one number 8 is replaced by 28, find the new average.
**Steps**:
1. Old sum $= 5 \times 24 = 120$.
2. New sum $= 120 - 8 + 28 = 140$.
3. New average $= \frac{140}{5} = 28$.
**Final Answer**: 28

## Solved Example 3: HCF and LCM Product Rule
**Question**: The HCF of two numbers is 12 and their LCM is 360. If one number is 24, find the other number.
**Steps**:
1. $\text{Other number} = \frac{12 \times 360}{24} = 180$.
**Final Answer**: 180
