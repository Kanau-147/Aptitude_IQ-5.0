# Production Schedules, Maintenance Cycles, Defect Yield & Optimization

## Factory & Multi-Machine Work Schedules
- **Independent Machine Duty Cycle**: If machine $M_i$ works continuously for $w_i$ hours and then stops for a maintenance break of $r_i$ hours:
  - Cycle period $T_i = w_i + r_i$ hours.
  - Active working hours in $k$ complete cycles plus remainder $rem = t \bmod T_i$:
    $$\text{Active}_i(t) = \left\lfloor \frac{t}{T_i} \right\rfloor w_i + \min(rem, w_i)$$
- **Example Active Schedule Tracking**:
  - Machine A (3 hr work + 1 hr break, cycle $= 4$ hr): active during hours `(0-3), (4-7), (8-11), (12-15)...`
  - Machine B (4 hr work + 1 hr break, cycle $= 5$ hr): active during hours `(0-4), (5-9), (10-14), (15-19)...`
  - Machine C (continuous): active during every hour `t >= 0`.
  - Joint cycle repeats every $\text{LCM}(4, 5) = 20$ hours (or $\text{LCM}(T_1, T_2, T_3)$ in general).

## Defective Unit Filtering & Quality Control Yield
- **Deterministic Periodic Defect ("Every $k$-th unit is defective")**:
  - In $U$ produced units, defective count $= \lfloor U / k \rfloor$ (or steady-state fraction $\frac{1}{k}$).
  - Non-defective units $= U - \lfloor U / k \rfloor$, asymptotic yield $= \frac{k - 1}{k}$.
  - For Machine A (every 5th defective): good yield $= \frac{4}{5} = 0.80$.
  - For Machine B (every 6th defective): good yield $= \frac{5}{6} \approx 0.8333$.
- **Bernoulli Defect Probability $p$ (Random Independent Defect)**:
  - Single unit non-defective probability: $P(\text{Non-defective}) = 1 - p$.
  - Binomial count in sample of size $n$: $P(X = k) = \binom{n}{k} p^k (1 - p)^{n - k}$.
  - Expected non-defective units out of $N$ produced $= N(1 - p)$.
- **Missing Production Rate Check**: To compute exact clock hours required to reach a numerical target $N_{\text{good}}$ (e.g., 100 non-defective units), each machine's **production speed** (units/hour or hours/unit) MUST be known. If production rates are missing from the problem statement, solve all solvable probability/LCM sub-parts and state the algebraic formula in terms of rates $r_A, r_B, r_C$ clearly identifying the missing input rates.

## Synchronizing Production Cycles Using LCM
- **Why LCM Identifies Cycle Alignment**: If machines or batches operate on periods $p_1, p_2, p_3$ (such as $12, 15, 20$ units or minutes), prime factorization gives:
  $$12 = 2^2 \cdot 3, \quad 15 = 3 \cdot 5, \quad 20 = 2^2 \cdot 5 \implies \text{LCM}(12, 15, 20) = 2^2 \cdot 3 \cdot 5 = 60$$
- **Interpretation**: After every $60$ hours (or units/minutes), all machines simultaneously complete an exact whole number of individual cycles ($5$, $4$, and $3$ cycles respectively) and restart in phase together, making $60$ the fundamental recurring super-cycle for planning maintenance and batch output.

## Solved Example: Combined Production with Breaks, Defects & Binomial Check
**Question**: Machines A (6 units/hr, 3h on/1h off, every 5th unit defective), B (6 units/hr, 4h on/1h off, every 6th unit defective), and C (10 units/hr, continuous, defect probability $1/10$) run from $t=0$. Find expected good units in the first 4 hours and $P(X=2)$ defective out of 10 sampled from C.
**Steps**:
1. In 4 hours: A works 3 hrs -> $18$ total units, every 5th defective ($\lfloor 18/5 \rfloor = 3$ bad) -> $15$ good units. B works 4 hrs -> $24$ total units, every 6th defective ($4$ bad) -> $20$ good units. C works 4 hrs -> $40 \times 0.9 = 36$ expected good units. Total $= 15 + 20 + 36 = 71$ good units.
2. For C sample ($n=10, p=0.1$): $P(X=2) = \binom{10}{2}(0.1)^2(0.9)^8 = 45 \times 0.01 \times 0.43046721 \approx 0.1937$.
**Final Answer**: 71 non-defective units in 4 hours; P(X = 2) = 0.1937
