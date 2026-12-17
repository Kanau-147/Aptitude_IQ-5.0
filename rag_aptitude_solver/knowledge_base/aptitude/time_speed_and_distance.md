# Time, Speed, Distance, Trains, Boats and Circular Tracks

## Core Formulas and Concepts
- **Basic Relation**: $\text{Distance} = \text{Speed} \times \text{Time}$.
- **Unit Conversion**:
  - $\text{km/h to m/s}$: multiply by $\frac{5}{18}$.
  - $\text{m/s to km/h}$: multiply by $\frac{18}{5}$.
- **Average Speed**:
  - General: $\frac{\text{Total Distance}}{\text{Total Time}}$.
  - Equal distances at speeds $x, y$: Harmonic Mean $= \frac{2xy}{x + y}$; three equal distances at $x, y, z$: $\frac{3xyz}{xy + yz + zx}$.
- **Train Problems**:
  - Passing a pole/person: distance $= L_{\text{train}}$.
  - Passing a platform/bridge: distance $= L_{\text{train}} + L_{\text{platform}}$.
  - Passing a second moving train: distance $= L_1 + L_2$, relative speed $= |v_1 - v_2|$ (same direction) or $v_1 + v_2$ (opposite direction).
- **Boats and Streams**:
  - Downstream speed $D = u + v$, Upstream speed $U = u - v$ ($u$ = boat speed in still water, $v$ = stream speed).
  - $u = \frac{D + U}{2}$, $v = \frac{D - U}{2}$.
- **Stoppages & Late/Early Arrival**:
  - **Stoppage time per hour**: $\frac{\text{Speed without stoppages} - \text{Speed with stoppages}}{\text{Speed without stoppages}} \times 60\text{ minutes/hour}$.
  - **Changing speed ($a$ vs $b$) changing arrival time by $\Delta t$**: Distance $= \frac{a \cdot b}{|a - b|} \times \Delta t$.
- **Circular Track (Length $C$, speeds $v_1 > v_2$)**:
  - First meeting anywhere: $\frac{C}{v_1 - v_2}$ (same dir) or $\frac{C}{v_1 + v_2}$ (opposite dir).
  - First meeting **at the starting point**: $\text{LCM}\left(\frac{C}{v_1}, \frac{C}{v_2}\right)$.

## Solved Example 1: Train Passing a Pole & Stoppages
**Question**: A train 240 m long passes a pole in 12 seconds. Find its speed in km/h. Also, if a bus averages 60 km/h without stoppages and 45 km/h with stoppages, find stoppage minutes per hour.
**Steps**:
1. Speed $= \frac{240}{12} = 20\text{ m/s} = 20 \times \frac{18}{5} = 72\text{ km/h}$.
2. Stoppage $= \frac{60 - 45}{60} \times 60 = 15\text{ minutes/hour}$.
**Final Answer**: 72 km/h and 15 min/hr

## Solved Example 2: Boats and Streams & Early/Late Distance
**Question**: A boat goes 24 km downstream in 2 hours and returns upstream in 3 hours. Find the speed of the stream.
**Steps**:
1. $D = \frac{24}{2} = 12\text{ km/h}$, $U = \frac{24}{3} = 8\text{ km/h}$.
2. Stream speed $v = \frac{12 - 8}{2} = 2\text{ km/h}$.
**Final Answer**: 2 km/h
