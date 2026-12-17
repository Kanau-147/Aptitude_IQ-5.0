# Engineering Statistics, Curve Fitting, Regression & Hypothesis Testing

## Curve Fitting & Least Squares Method
- **Fitting a Straight Line ($y = a + bx$)**: Normal equations for $n$ data points $(x_i, y_i)$:
  $$\sum y_i = na + b\sum x_i, \quad \sum x_i y_i = a\sum x_i + b\sum x_i^2$$
- **Fitting a Parabola ($y = a + bx + cx^2$)**: Solve $3 \times 3$ normal equations using $\sum y, \sum xy, \sum x^2 y$.
- **Fitting Exponential ($y = ae^{bx}$) or Power ($y = ax^b$) Curves**: Take $\ln$ on both sides ($\ln y = \ln a + bx$ or $\ln y = \ln a + b\ln x$) and apply linear least squares.

## Correlation & Linear Regression
- **Karl Pearson's Correlation Coefficient ($r$)**:
  $$r = \frac{\operatorname{Cov}(X,Y)}{\sigma_X \sigma_Y} = \frac{n\sum xy - (\sum x)(\sum y)}{\sqrt{\left[n\sum x^2 - (\sum x)^2\right]\left[n\sum y^2 - (\sum y)^2\right]}}, \quad -1 \le r \le 1$$
- **Rank Correlation (Spearman's $\rho$)**: $\rho = 1 - \frac{6\sum d_i^2}{n(n^2 - 1)}$ (when no ties; add $\frac{m^3 - m}{12}$ correction per tied rank group).
- **Regression Lines (intersect at $(\bar{x}, \bar{y})$)**:
  - Regression of $Y$ on $X$: $y - \bar{y} = b_{yx}(x - \bar{x})$, where $b_{yx} = r\frac{\sigma_y}{\sigma_x} = \frac{\operatorname{Cov}(X,Y)}{\sigma_x^2}$.
  - Regression of $X$ on $Y$: $x - \bar{x} = b_{xy}(y - \bar{y})$, where $b_{xy} = r\frac{\sigma_x}{\sigma_y}$.
  - **Key Identity**: $r^2 = b_{yx} \cdot b_{xy}$ (both regression slopes share the same sign as $r$).

## Hypothesis Testing & Markov Chains (Engineering M4)
- **Standard Error & Large-Sample $Z$-Test**: $Z = \frac{\bar{x} - \mu}{\sigma / \sqrt{n}}$ (compare $|Z|$ vs $1.96$ at $5\%$ two-tailed significance, $2.58$ at $1\%$).
- **Student's $t$-Test (Small Sample $n < 30$, unknown $\sigma$)**: $t = \frac{\bar{x} - \mu}{s / \sqrt{n}}$ with $df = n - 1$, where $s^2 = \frac{1}{n-1}\sum (x_i - \bar{x})^2$.
- **Chi-Square ($\chi^2$) Goodness-of-Fit & Independence**: $\chi^2 = \sum \frac{(O_i - E_i)^2}{E_i}$ ($O_i$ observed, $E_i$ expected).
- **Discrete-Time Markov Chain**: Transition probability matrix $P = [p_{ij}]$ has non-negative entries and each row sums to $1$. $n$-step probabilities $= P^n$. Stationary distribution $\pi$ satisfies $\pi P = \pi$ with $\sum \pi_i = 1$.

## Solved Example: Regression Slopes to Correlation
**Question**: If the regression coefficients are $b_{yx} = 0.8$ and $b_{xy} = 0.45$, find the correlation coefficient $r$.
**Steps**:
1. $r = \sqrt{b_{yx} \cdot b_{xy}} = \sqrt{0.8 \times 0.45} = \sqrt{0.36} = +0.6$ (positive since both regression coefficients are positive).
**Final Answer**: 0.6
