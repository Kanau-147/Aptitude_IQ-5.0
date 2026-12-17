# Stocks, Shares, True Discount, Banker's Discount and Races

## Stocks and Shares
- **Face Value (Nominal Value)**: Fixed printed value of a share/stock (usually Rs. 100 unless stated otherwise). Dividend is always calculated on **Face Value**, never on Market Value.
- **Annual Income**: $\text{Income} = \frac{\text{Investment}}{\text{Market Value}} \times \text{Dividend per share}$, or $\text{Number of Shares} \times \text{Dividend per share}$.
- **Number of Shares Purchased**: $\frac{\text{Total Investment}}{\text{Market Value per share}}$ (add brokerage to Market Value when buying; subtract brokerage when selling).
- **Yield % (Return on Investment)**: $\text{Yield}\% = \frac{\text{Dividend}\% \times \text{Face Value}}{\text{Market Value}}$.
- **Comparing Two Stocks**: Compare annual income per rupee invested, i.e., $\frac{\text{Dividend}_1}{\text{Market Value}_1}$ vs $\frac{\text{Dividend}_2}{\text{Market Value}_2}$.

## True Discount and Banker's Discount
- **Present Worth (PW) & True Discount (TD)**: Amount $A = PW + TD$.
  - $TD = \frac{PW \times R \times T}{100} = \frac{A \times R \times T}{100 + RT}$.
  - $PW = \frac{100 \times A}{100 + RT}$.
- **Banker's Discount (BD) & Banker's Gain (BG)**:
  - $BD = \frac{A \times R \times T}{100}$ (Simple Interest on Face Value $A$).
  - $BG = BD - TD = \frac{TD \times R \times T}{100} = \frac{TD^2}{PW}$.

## Races and Games of Skill
- **Head Start & Beat Distance**: In a race of length $L$ meters:
  - "A beats B by $d$ meters": When A finishes $L$ meters, B runs $(L - d)$ meters, so speed ratio $\frac{v_A}{v_B} = \frac{L}{L - d}$.
  - "A gives B a start of $d$ meters" and both finish together (dead heat): A runs $L$ while B runs $(L - d)$.
  - "A beats B by $t$ seconds": When A finishes $L$ in $T_A$ seconds, B needs $T_A + t$ seconds.
- **Three-Runner Transitivity**: Multiply speed ratios $\frac{v_A}{v_B} \times \frac{v_B}{v_C} = \frac{v_A}{v_C}$ to find by how many meters A beats C in an $L$-meter race.

## Solved Example 1: Yield on Stock & Brokerage
**Question**: Find the yield percentage on an 8% stock of face value Rs. 100 quoted at Rs. 125.
**Steps**:
1. Dividend per share $= \text{Rs. } 8$, Market Value $= \text{Rs. } 125$.
2. Yield $= \frac{8}{125} \times 100 = 6.4\%$.
**Final Answer**: 6.4%

## Solved Example 2: Races
**Question**: In a 1000 m race, A beats B by 100 m and B beats C by 100 m. By how many meters does A beat C?
**Steps**:
1. $\frac{v_A}{v_B} = \frac{1000}{900} = \frac{10}{9}$ and $\frac{v_B}{v_C} = \frac{1000}{900} = \frac{10}{9}$.
2. $\frac{v_A}{v_C} = \frac{10}{9} \times \frac{10}{9} = \frac{100}{81} = \frac{1000}{810}$.
3. When A runs $1000$ m, C runs $810$ m, so A beats C by $1000 - 810 = 190$ m.
**Final Answer**: 190 m
