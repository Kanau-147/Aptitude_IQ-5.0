# Time, Work, Pipes and Machine Schedules

## Core Formulas and Concepts
- **One-Hour / One-Day Work Rate**: If a worker or machine A completes a job in $d$ hours/days, A's unit-time work rate $= \frac{1}{d}$ of the job (or $r_A$ units per hour).
- **Combined Work**: If A takes $a$ hours and B takes $b$ hours, together their combined rate $= \frac{1}{a} + \frac{1}{b}$, so total time $= \frac{ab}{a + b}$. For three workers A, B, C: combined rate $= \frac{1}{a} + \frac{1}{b} + \frac{1}{c}$.
- **Man-Days / Machine-Hours Chain Rule**: $\frac{M_1 D_1 H_1 E_1}{W_1} = \frac{M_2 D_2 H_2 E_2}{W_2}$ (where $M$ = workers/machines, $D$ = days, $H$ = hours/day, $E$ = efficiency, $W$ = work output).
- **Wages & Efficiency**: Wages are strictly proportional to the **actual fraction of work completed** (not just time spent if efficiencies differ). If A is $k$ times as efficient as B, A's time $= \frac{1}{k}$ of B's time.
- **Pipes and Cisterns (Negative Work)**: An inlet pipe fills $+\frac{1}{a}$ per hour; an outlet leak empties $-\frac{1}{b}$ per hour. Net rate $= \frac{1}{a} - \frac{1}{b}$.

## Periodic Maintenance Breaks, Alternate Turns & Duty Cycles
- **Work-Break Duty Cycle**: If a machine works for $w$ hours and stops for an $r$-hour maintenance break, one full duty cycle lasts $T = w + r$ hours, during which the machine is active for only $w$ hours.
  - Output in one full cycle $= w \times (\text{hourly rate})$.
  - Total output up to hour $t$ across multiple machines equals the sum of each machine's active hours in $[0, t]$ multiplied by its net rate. Always simulate or check the **exact hour** where cumulative output reaches the target (a break does not earn output, and a machine may finish mid-cycle before its next break).
- **Simultaneous Cycle Alignment (LCM)**: Multiple machines with cycle lengths $T_1, T_2, T_3$ repeat their exact joint schedule every $\text{LCM}(T_1, T_2, T_3)$ hours.
- **Alternate Hours / Days**: Compute 2-turn or 3-turn cycle work first, divide target work by cycle work to get full cycles (floor), and step hour-by-hour for the remaining fractional work.

## Defective Output Yield & Non-Defective Production Rate
- **Periodic Defective Unit ("Every $k$-th unit is defective")**: Out of every $k$ produced units, $1$ is defective and $(k - 1)$ are non-defective.
  - Non-defective fraction (yield) $= \frac{k - 1}{k}$.
  - For example, if every 5th unit is defective, yield $= \frac{4}{5} = 80\%$; if every 6th unit is defective, yield $= \frac{5}{6}$.
- **Probabilistic Defective Rate**: If each unit is defective independently with probability $p$, then non-defective probability $= 1 - p$, and expected non-defective output per hour $= r \times (1 - p)$.
- **Target Non-Defective Units**: To obtain $N_{\text{good}}$ non-defective units from a machine or combined system with net good rate $R_{\text{good}}$ units/active hour, solve $\sum \text{active\_hours}_i(t) \times r_i \times \text{yield}_i \ge N_{\text{good}}$. Note: if exact production rate $r_i$ (units/hour or total time to produce a batch) is unspecified in a problem statement, identify the missing parameter explicitly before finalizing numeric hours.

## Solved Example 1: Two Workers Together & Leaving Midway
**Question**: A can do a piece of work in 15 days and B in 10 days. They work together for 4 days, then A leaves. In how many more days will B finish the remaining work?
**Steps**:
1. Combined 1-day work $= \frac{1}{15} + \frac{1}{10} = \frac{5}{30} = \frac{1}{6}$.
2. Work done in 4 days $= 4 \times \frac{1}{6} = \frac{2}{3}$. Remaining work $= 1 - \frac{2}{3} = \frac{1}{3}$.
3. B alone takes $\frac{1/3}{1/10} = \frac{10}{3} = 3\frac{1}{3}$ days.
**Final Answer**: 10/3 days

## Solved Example 2: Machine Schedules with Maintenance Breaks & Defect Yield
**Question**: Machine A produces 10 units/hour and stops every 3 hours for a 1-hour break (every 5th unit is defective). Machine C works continuously at 10 units/hour with defect probability $1/10$. Find the time needed to produce 100 expected non-defective units.
**Steps**:
1. Machine A duty cycle $= 3 + 1 = 4$ hours; active yield $= 10 \times \frac{4}{5} = 8$ non-defective units per active hour, so $3 \times 8 = 24$ units per 4-hour cycle.
2. Machine C continuous rate $= 10 \times \left(1 - \frac{1}{10}\right) = 9$ non-defective units per hour, so $4 \times 9 = 36$ units per 4-hour block.
3. Together in 4 hours: $24 + 36 = 60$ good units. Check hours 5 and 6 (both active): $+ (8 + 9) \times 2 = 34$ -> total $94$ good units in 6 hours. In hour 7 (both active), combined rate $= 17$ units/hr, so remaining $6$ units take $\frac{6}{17} \approx 0.35$ hours. Total $= 6\frac{6}{17}$ hours.
**Final Answer**: 6.35 hours (108/17 hours)

## Solved Example 3: Pipes Filling and Emptying
**Question**: Pipe A fills a tank in 4 hours and Pipe B empties it in 12 hours. If both are opened together, in how many hours is the tank filled?
**Steps**:
1. Net 1-hour work $= \frac{1}{4} - \frac{1}{12} = \frac{2}{12} = \frac{1}{6}$.
2. Time $= 6$ hours.
**Final Answer**: 6 hours
