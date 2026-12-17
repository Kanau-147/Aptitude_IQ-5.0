# 1st PUC Conic Sections, 3D Geometry, Permutations and Statistics

## Hyperbola, Parabola and Ellipse (Conic Sections)
- **Parabola**:
  - $y^2 = 4ax$: focus $(a,0)$, vertex $(0,0)$, directrix $x = -a$, latus rectum $= 4a$.
  - $x^2 = 4ay$: focus $(0,a)$, directrix $y = -a$, latus rectum $= 4a$.
- **Ellipse** ($\frac{x^2}{a^2} + \frac{y^2}{b^2} = 1, a > b$): foci $(\pm c, 0)$ where $c^2 = a^2 - b^2$, eccentricity $e = \frac{c}{a} < 1$, latus rectum $= \frac{2b^2}{a}$.
- **Hyperbola** ($\frac{x^2}{a^2} - \frac{y^2}{b^2} = 1$): foci $(\pm c, 0)$ where $c^2 = a^2 + b^2$, eccentricity $e = \frac{c}{a} > 1$, latus rectum $= \frac{2b^2}{a}$, conjugate axis $= 2b$, transverse axis $= 2a$.

## Introduction to 3D Geometry (Class 11)
- **Distance Formula**: $\sqrt{(x_2 - x_1)^2 + (y_2 - y_1)^2 + (z_2 - z_1)^2}$.
- **Section Formula ($m:n$ internal)**: $\left(\frac{mx_2 + nx_1}{m+n}, \frac{my_2 + ny_1}{m+n}, \frac{mz_2 + nz_1}{m+n}\right)$ (use minus for external division).
- **Centroid of Tetrahedron**: Average of the 4 vertices $\left(\frac{\sum x_i}{4}, \frac{\sum y_i}{4}, \frac{\sum z_i}{4}\right)$.

## Statistics: Dispersion, Variance & Standard Deviation (1st PUC)
- **Mean Deviation about Mean**: $\text{MD}(\bar{x}) = \frac{1}{N} \sum f_i |x_i - \bar{x}|$.
- **Variance ($\sigma^2$)**: $\sigma^2 = \frac{1}{N} \sum f_i (x_i - \bar{x})^2 = \left(\frac{1}{N}\sum f_i x_i^2\right) - \bar{x}^2$.
- **Standard Deviation ($\sigma$)**: $\sqrt{\sigma^2}$.
- **Coefficient of Variation (CV)**: $\frac{\sigma}{\bar{x}} \times 100$ (smaller CV = more consistent data).
- **Shift / Scale Property**: Adding a constant $k$ to all observations does NOT change variance or SD; multiplying all observations by $c$ scales SD by $|c|$ and variance by $c^2$.

## Solved Example: Variance and Eccentricity of Hyperbola
**Question**: Find the eccentricity of the hyperbola $\frac{x^2}{9} - \frac{y^2}{16} = 1$ and the variance of `{2, 4, 6, 8, 10}`.
**Steps**:
1. Hyperbola: $a^2 = 9, b^2 = 16 \implies c = \sqrt{9 + 16} = 5$, $e = \frac{c}{a} = \frac{5}{3}$.
2. Data `{2,4,6,8,10}`: mean $\bar{x} = 6$; squared deviations $= 16 + 4 + 0 + 4 + 16 = 40$; variance $= \frac{40}{5} = 8$.
**Final Answer**: 5/3 and 8
