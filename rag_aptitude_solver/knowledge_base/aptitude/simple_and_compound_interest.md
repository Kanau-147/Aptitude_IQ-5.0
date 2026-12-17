# Simple and Compound Interest, Installments and Growth

## Core Formulas and Concepts
- **Simple Interest (SI)**: $SI = \frac{P \times R \times T}{100}$, Total Amount $A = P + SI = P\left(1 + \frac{RT}{100}\right)$.
- **Doubling / Tripling Time (SI)**: Sum becomes $n$ times at rate $R\%$ in $T = \frac{(n - 1) \times 100}{R}$ years.
- **Compound Interest (CI) — Annual Compounding**:
  $A = P\left(1 + \frac{R}{100}\right)^T$, and $CI = A - P$.
- **Half-Yearly & Quarterly Compounding**:
  - Half-yearly: $A = P\left(1 + \frac{R}{200}\right)^{2T}$; Quarterly: $A = P\left(1 + \frac{R}{400}\right)^{4T}$; Monthly: $A = P\left(1 + \frac{R}{1200}\right)^{12T}$.
- **Different Annual Rates ($R_1\%, R_2\%, R_3\%$)**: $A = P\left(1 + \frac{R_1}{100}\right)\left(1 + \frac{R_2}{100}\right)\left(1 + \frac{R_3}{100}\right)$.
- **Fractional Time ($2\frac{a}{b}$ years)**: $A = P\left(1 + \frac{R}{100}\right)^2 \left(1 + \frac{(a/b)R}{100}\right)$.
- **Difference Between CI and SI**:
  - For 2 years: $CI - SI = P\left(\frac{R}{100}\right)^2$.
  - For 3 years: $CI - SI = P\left(\frac{R}{100}\right)^2 \left(3 + \frac{R}{100}\right)$.
- **Equal Annual Installments (CI)**: Borrowing $P$ repaid in $n$ equal annual installments $x$ at rate $R\%$:
  $$P = \frac{x}{1 + r} + \frac{x}{(1 + r)^2} + \dots + \frac{x}{(1 + r)^n}, \quad r = \frac{R}{100}$$
- **Doubling Rule (CI)**: If a sum becomes $k$ times in $t$ years, it becomes $k^m$ times in $m \cdot t$ years.

## Solved Example 1: CI-SI Difference & Half-Yearly Compounding
**Question**: Find the difference between CI and SI on Rs. 10,000 at 8% p.a. for 2 years. Also find the amount for Rs. 5,000 at 8% SI for 3 years.
**Steps**:
1. $CI - SI = 10000 \times (0.08)^2 = 10000 \times 0.0064 = \text{Rs. } 64$.
2. $SI = \frac{5000 \times 8 \times 3}{100} = 1200 \implies A = 5000 + 1200 = \text{Rs. } 6,200$.
**Final Answer**: Rs. 64 and Rs. 6,200

## Solved Example 2: Compound Interest & Installment
**Question**: Find the compound interest on Rs. 8,000 at 10% p.a. for 2 years, and the equal annual installment to repay Rs. 2,100 in 2 years at 10% CI.
**Steps**:
1. $A = 8000 \times (1.10)^2 = 9680 \implies CI = 9680 - 8000 = 1680$.
2. Installment: $2100 = \frac{x}{1.1} + \frac{x}{1.21} = x \cdot \frac{2.1}{1.21} \implies x = \frac{2100 \times 1.21}{2.1} = 1210$.
**Final Answer**: Rs. 1,680 and Rs. 1,210
