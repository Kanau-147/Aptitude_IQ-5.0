# Syllogisms, Seating Arrangement, Ranking and Data Sufficiency

## Syllogisms (Venn Diagram & Deductive Rules)
- **Four Categorical Statements:**
  - **Universal Positive (All A are B):** Circle A inside Circle B. Immediate conversion: *Some B are A* (true), *Some A are B* (true). Never assume *All B are A*.
  - **Universal Negative (No A is B):** Disjoint circles. Equivalent to *No B is A*.
  - **Particular Positive (Some A are B):** Overlapping circles. Equivalent to *Some B are A*.
  - **Particular Negative (Some A are not B):** No valid direct conversion.
- **Complementary "Either / Or" Pair Rule:** Two individual false conclusions form an *Either I or II follows* pair when:
  1. Both contain the **same subject and predicate**, AND
  2. One is **Positive** and the other is **Negative** (e.g., *Some A are B* + *No A is B*, or *All A are B* + *Some A are not B*).
- **Possibility Cases ("Can be" / "May be"):** A possibility conclusion is **True** if at least one valid Venn diagram satisfies all given statements without contradiction.

## Seating Arrangement (Linear & Circular)
- **Linear Row Facing North:** Left is towards start (West), Right is towards end (East). Facing South reverses left and right.
- **Circular Arrangement:**
  - **Facing Center:** Left = Clockwise, Right = Counter-clockwise.
  - **Facing Outside:** Left = Counter-clockwise, Right = Clockwise.
  - **Key Strategy:** Always fix the entity with the most definite constraints first, and treat "who/which" as referring to the immediately preceding person, whereas "and/but" refers to the first subject of the sentence.

## Ranking, Order & Data Sufficiency
- **Row Ranking Formula:**
  $$\text{Total} = \text{Left Rank} + \text{Right Rank} - 1$$
  - Position from opposite end $= (\text{Total} + 1) - \text{Given Position}$.
- **Minimum Overlap Rule:** When two people $A$ (left $L$) and $B$ (right $R$) have $M$ people between them:
  - Maximum total $= L + R + M$.
  - Minimum total (overlapping case) $= L + R - M - 2$ (valid only when $L > M + 1$ and $R > M + 1$).
- **Data Sufficiency Checklist:** Evaluate Statement I alone first, then Statement II alone; combine I + II ONLY if neither suffices independently. Never assume numeric values unless uniquely determined.
