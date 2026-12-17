# Data Sufficiency, Cubes, Order-Ranking and Logical Venn Diagrams

## Data Sufficiency (Placement Protocol)
- Given a question followed by Statement I and Statement II (do NOT assume values not stated):
  - **Option A**: Statement I alone is sufficient, while II alone is not.
  - **Option B**: Statement II alone is sufficient, while I alone is not.
  - **Option C**: Either I alone OR II alone is sufficient.
  - **Option D**: Both I and II together are NOT sufficient.
  - **Option E**: Both I and II together are necessary and sufficient.
- **Golden Rule**: "Sufficient" means the statement yields a **unique, definite** answer. A "No" to a Yes/No question (e.g., proving $x$ is NOT prime) is also **sufficient**! Never carry facts from Statement I into testing Statement II alone.

## Order, Ranking and Comparison
- **Total Persons in a Row**: $\text{Total} = \text{Left Rank} + \text{Right Rank} - 1$.
- **Interchange Rule**: If A shifts from position $p_1$ to $p_2$ after interchange with B (originally at $q_1$), then $\text{Total} = p_2 + q_1 - 1$.
- **Minimum vs Maximum People Between Two Persons**:
  - **Non-overlapping (Maximum)**: $\text{Total} = L + R + \text{Between}$ (when $L + R < \text{Total}$).
  - **Overlapping (Minimum)**: $\text{Total} = L + R - \text{Between} - 2$ (possible only when $\text{Between} \le \min(L, R) - 2$).

## Logical Venn Diagrams & Cuboid Cuts
- **Venn Diagram Category Logic**:
  - Complete containment (All Dogs are Animals, All Animals are Living Things): 3 concentric circles.
  - Partial overlap across all three (Doctors, Authors, Women): 3 mutually intersecting circles.
  - Disjoint subsets inside one superset (Apples, Bananas, Fruits): 2 separate circles inside 1 outer circle.
- **Cutting a Cuboid of Dimensions $L \times B \times H$**:
  - Minimum cuts to obtain $P \times Q \times R$ identical smaller blocks $= (P - 1) + (Q - 1) + (R - 1)$.
  - Maximum identical pieces with $n$ total cuts (split as evenly as possible into $a + b + c = n$): $(a + 1)(b + 1)(c + 1)$.

## Solved Example: Order & Ranking + Cube Cuts
**Question**: In a row of students, Ravi is 14th from the left and 19th from the right. Also find the minimum cuts needed to cut a cube into 60 identical pieces.
**Steps**:
1. Total students $= 14 + 19 - 1 = 32$.
2. Factorize $60 = 3 \times 4 \times 5$ (factors as close as possible to minimize sum of cuts): cuts $= (3-1) + (4-1) + (5-1) = 2 + 3 + 4 = 9$ cuts.
**Final Answer**: 32 students and 9 cuts
