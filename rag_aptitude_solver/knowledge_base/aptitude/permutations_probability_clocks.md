# Permutations, Combinations, Probability, Binomial Trials and Clocks

## Permutations and Combinations
- **Fundamental Principle of Counting**: Multiplication rule for independent sequential choices ($m \times n$); Addition rule for mutually exclusive cases ($m + n$).
- **Factorial**: $n! = n \times (n-1) \times \dots \times 1$, with $0! = 1$.
- **Permutations (order matters)**: ${}^nP_r = \frac{n!}{(n-r)!}$. Circular permutations of $n$ distinct objects: $(n - 1)!$ (and $\frac{(n-1)!}{2}$ for symmetric necklaces/garlands).
- **Repeated Objects**: Distinct arrangements of $n$ items with $p, q, \dots$ identical items $= \frac{n!}{p!q!\dots}$.
- **Combinations (selection only)**: ${}^nC_r = \frac{n!}{r!(n-r)!}$, with ${}^nC_r = {}^nC_{n-r}$ and ${}^nC_0 + {}^nC_1 + \dots + {}^nC_n = 2^n$.
- **Derangements $D_n$**: Number of ways no item goes to its original position $= n!\left(1 - \frac{1}{1!} + \frac{1}{2!} - \dots + \frac{(-1)^n}{n!}\right)$. ($D_2=1, D_3=2, D_4=9$).

## Probability & Conditional Rules
- **Classical Probability**: $P(E) = \frac{\text{Favorable outcomes}}{\text{Total equally likely outcomes}}$, $0 \le P(E) \le 1$.
- **Complement Rule**: $P(\text{not } E) = 1 - P(E)$. If probability of defective item is $p$, probability of non-defective item $= 1 - p$.
- **Addition Rule**: $P(A \cup B) = P(A) + P(B) - P(A \cap B)$ (for mutually exclusive events, $P(A \cap B) = 0$).
- **Multiplication & Conditional Probability**: $P(A \cap B) = P(A) \cdot P(B|A)$. For independent events, $P(A \cap B) = P(A) \cdot P(B)$.
- **"At Least One" Trick**: $P(\text{at least one success in } n \text{ independent trials}) = 1 - P(\text{zero successes}) = 1 - (1 - p)^n$.
- **Standard Sample Spaces**: 2 dice $= 36$ outcomes; 52-card deck $= 4$ suits $\times 13$ ranks ($12$ face cards, $26$ red, $26$ black).

## Binomial Probability (Repeated Independent Trials)
- When an experiment has $n$ independent Bernoulli trials, each with success probability $p$ (e.g., defective unit probability $p$, non-defective $q = 1 - p$):
  $$P(X = k) = \binom{n}{k} p^k (1 - p)^{n - k}, \quad \text{where } \binom{n}{k} = \frac{n!}{k!(n-k)!}$$
- **Mean (Expected Count)**: $\mu = E[X] = n p$.
- **Variance & Standard Deviation**: $\sigma^2 = n p (1 - p)$, $\sigma = \sqrt{np(1-p)}$.
- **Quality Control Example (Randomly Selected Units)**: If defect probability is $p = \frac{1}{10} = 0.1$, then $P(\text{non-defective}) = 1 - 0.1 = 0.9$. Out of $n = 10$ randomly selected units, probability of exactly $k = 2$ defective units is $\binom{10}{2} (0.1)^2 (0.9)^8 = 45 \times 0.01 \times 0.43046721 = 0.1937102445 \approx 0.1937$.

## Clocks and Calendars
- **Angle between clock hands** at $H$ hours $M$ minutes: $\theta = \left|30H - \frac{11}{2}M\right|$ (use $360^\circ - \theta$ for the smaller reflex angle if $\theta > 180^\circ$).
- **Hand Overlaps & Straight Lines**: Hands coincide $11$ times in $12$ hours ($22$ times in 24 hours); they are at $180^\circ$ $11$ times in 12 hours and at $90^\circ$ $22$ times in 12 hours ($44$ times in 24 hours).
- **Mirror Time**: Subtract $(H:M)$ from `11:60` (or `23:60` for 24-hour).
- **Odd days**: Ordinary year = 1 odd day, Leap year = 2 odd days.

## Solved Example: Binomial Defect Probability & Non-Defective Unit
**Question**: A machine produces defective units with probability $1/10$. Find (a) the probability that a randomly selected unit is non-defective, and (b) if 10 units are selected, the probability that exactly 2 are defective.
**Steps**:
1. $P(\text{non-defective}) = 1 - \frac{1}{10} = \frac{9}{10} = 0.9$.
2. Using Binomial formula with $n = 10, k = 2, p = 0.1, 1 - p = 0.9$:
   ${}^{10}C_2 = \frac{10 \times 9}{2} = 45$.
   $P(X = 2) = 45 \times (0.1)^2 \times (0.9)^8 = 45 \times 0.01 \times 0.43046721 = 0.1937102445$.
**Final Answer**: 0.9 (9/10) and 0.1937 (about 19.37%)

## Solved Example: Clock Angle
**Question**: Find the acute angle between the hour and minute hands at 3:30.
**Steps**:
1. $\theta = |30(3) - 5.5(30)| = |90 - 165| = 75^\circ$.
**Final Answer**: 75 degrees
