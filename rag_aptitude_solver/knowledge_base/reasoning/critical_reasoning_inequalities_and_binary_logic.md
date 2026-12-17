# Critical Reasoning, Coded Inequalities, Binary Logic & Clock Error

## Coded Inequalities
- Symbols map relations ($>, \ge, =, <, \le$). Build a unified chain between variables from given statements before testing conclusions.
- **Golden Priority Rules** along any valid chain from $A$ to $B$:
  - Strict dominance: If every link goes same direction and at least one is strict (`>` or `<`), conclusion is strict (`A > B` or `A < B`).
  - Non-strict only: If all links are `>=` or `=` (at least one `>=`), valid conclusion is `>=`.
  - **Opposite signs (`>` and `<`) between $A$ and $B$**: **No definite relation** can be concluded (`Either/Or` applies ONLY if conclusions cover `>`, `<`, and `=` exhaustively — i.e., all 3 signs!).

## Machine Input-Output & Shifting Logic
- Compare **Input -> Step I -> Step II -> Final Step** by tracking:
  - Word arrangement rules (alphabetical ascending/descending, word length, vowel/consonant start).
  - Number arrangement rules (ascending/descending, even-odd separation, digit sum).
  - Single-end vs double-end (left+right simultaneous) shifting at each step.

## Critical Reasoning: Assumptions, Arguments, Courses of Action & Cause-Effect
- **Assumption**: An **unstated premise** that MUST be true for the author's conclusion to hold (apply Negation Test: negating a valid assumption destroys the argument). Reject external assumptions not tied to the statement.
- **Strong vs Weak Arguments**: Strong arguments address direct impact, feasibility, and real consequences; weak arguments rely on vague generalizations, mere copying of others, or trivial comparisons.
- **Course of Action**: Must be practical, directly solve or mitigate the stated problem, and avoid extreme/unrealistic measures.
- **Cause & Effect**: Check temporal priority (cause precedes effect) and whether both are independent effects of a common cause.

## Binary Logic (Truth-Tellers, Liars & Alternators) & Clock Gain/Loss
- **Binary Logic**: Test each candidate as Truth-Teller (all statements True), Liar (all statements False), or Alternator (T-F-T or F-T-F) and eliminate any assignment yielding a contradiction.
- **Faulty Clock Gain/Loss**:
  - Hands of an accurate clock coincide every $\frac{720}{11} = 65\frac{5}{11}$ minutes.
  - If a clock's hands coincide every $M$ minutes: $M < 65\frac{5}{11} \implies$ clock is **gaining**; $M > 65\frac{5}{11} \implies$ clock is **losing**.
  - Total gain/loss in $T$ hours $= \left(\frac{720/11 - M}{M}\right) \times 60 \times T$ minutes.
- **Water Image vs Mirror Image**: Vertical mirror swaps Left $\leftrightarrow$ Right (clock time `11:60 - H:M`); horizontal water image swaps Top $\leftrightarrow$ Bottom (`18:30 - H:M`, borrowing 60 min from 18 if $M > 30$).

## Solved Example: Coded Inequalities & Faulty Clock
**Question**: Statements: $P > Q \ge R = S$, $T \le S$. Which holds: (I) $P > T$, (II) $Q = T$? Also, how much time does a clock gain/lose per hour if its hands coincide every 65 minutes?
**Steps**:
1. Chain: $P > Q \ge R = S \ge T$. Since strict `>` appears from $P$ to $T$ in the same direction, **$P > T$ is definitely True**; $Q \ge T$ allows $Q > T$ or $Q = T$, so (II) alone is not definitely true.
2. Accurate interval $= \frac{720}{11} = 65\frac{5}{11}$ min. Since $65 < 65\frac{5}{11}$, the clock gains $\frac{720/11 - 65}{65} \times 60 = \frac{5/11}{65} \times 60 = \frac{60}{143}$ minutes per hour.
**Final Answer**: Only I follows; clock gains 60/143 min/hr
