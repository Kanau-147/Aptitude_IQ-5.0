"""Concept Dependency Graph (DAG) and Personalized Learning Path Engine.

Uses `networkx` when installed and provides a pure-Python BFS/DFS DAG fallback so
all prerequisite traversal, cycle prevention, and personalized path generation work
reliably in both minimal and full environments.
"""
from __future__ import annotations

from collections import Counter, defaultdict, deque
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from core.student_db import (
    delete_concept_edge,
    get_learning_activities,
    get_student_attempts,
    get_student_mastery_map,
    list_concept_edges,
    save_concept_edge,
)

# Sub-skill micro-progressions used to build concrete, non-generic learning paths
SUBSKILL_ROADMAPS: dict[str, list[str]] = {
    "Number System & Fractions": [
        "1. Divisibility rules & prime factorization",
        "2. Fraction simplification & decimal conversion",
        "3. BODMAS & exact arithmetic order",
    ],
    "Percentages": [
        "1. Fraction-to-percentage equivalences (1/2, 1/4, 1/5, 1/8)",
        "2. Finding X% of Y and percentage increase/decrease",
        "3. Successive percentage change multipliers",
        "4. Inverse price-consumption percentage problems",
    ],
    "Profit and Loss": [
        "1. Cost Price (CP) vs Selling Price (SP) & base rule",
        "2. Profit % and Loss % always relative to CP",
        "3. Computing CP from SP and given Profit/Loss %",
        "4. Marked Price, discounts, and net gain %",
    ],
    "Simple Interest": [
        "1. SI = (P × R × T) / 100 & time-unit conversion",
        "2. Solving for unknown Rate or Time",
        "3. Amount = P + SI and sum-doubling problems",
    ],
    "Compound Interest": [
        "1. Prerequisite check: percentage growth multiplier (1 + R/100)",
        "2. Powers & exponential compounding over n years",
        "3. CI formula P(1 + R/100)^n - P vs Simple Interest",
        "4. Half-yearly/quarterly compounding adjustments",
        "5. 2-year CI - SI shortcut: P(R/100)^2",
    ],
    "Ratio and Proportion": [
        "1. Simplifying ratios and dividing a total in ratio a:b",
        "2. Linking chained ratios (A:B and B:C -> A:B:C)",
        "3. Cross-multiplication word problems with shifts",
    ],
    "Time and Work": [
        "1. Single-worker daily rate (1 / total days)",
        "2. LCM total-work unit representation",
        "3. Combined work rates for two or three workers",
        "4. Workers leaving early or joining midway",
        "5. Pipes and cisterns with negative outlet rates",
    ],
    "Pipes and Cisterns": [
        "1. Positive inlet fill rates vs negative outlet empty rates",
        "2. Net hourly fraction filled when pipes run together",
        "3. Alternate-hour pipe operation cycles",
    ],
    "Time, Speed and Distance": [
        "1. Speed = Distance / Time rearrangement",
        "2. km/h <-> m/s conversion using 5/18 and 18/5",
        "3. Average speed harmonic mean vs arithmetic mean",
        "4. Relative speed (same vs opposite direction) & train length",
    ],
    "Averages": [
        "1. Sum = Average × Count relationship",
        "2. Effect of adding or removing an observation",
        "3. Weighted averages across groups",
    ],
    "HCF and LCM": [
        "1. Prime factorization & Euclidean GCD",
        "2. Product identity: HCF × LCM = a × b",
        "3. Remainder problems using LCM(d1, d2, d3) + r",
    ],
    "Number Series": [
        "1. First-order constant difference check",
        "2. Second-order differences & alternating series",
        "3. Multiplier + offset rules (2x + 1, squares +/- k)",
    ],
    "Logical Reasoning": [
        "1. Blood-relation decomposition (step-by-step tree)",
        "2. Direction sense & Pythagorean net displacement",
        "3. Letter-shift & pattern coding rules",
    ],
    "Quadratic Equations": [
        "1. Splitting the middle term & difference of squares",
        "2. Quadratic formula & discriminant (b^2 - 4ac)",
        "3. Vieta's formulas: sum (-b/a) and product (c/a) of roots",
    ],
    "Arithmetic Progressions": [
        "1. Identifying first term a and common difference d",
        "2. nth term formula a_n = a + (n - 1)d",
        "3. Sum of n terms S_n = n/2 [2a + (n - 1)d]",
    ],
    "Limits and Derivatives": [
        "1. Direct substitution for continuous polynomials",
        "2. Algebraic factoring to resolve 0/0 limits",
        "3. Power rule & basic derivative evaluation",
    ],
    "Integrals and Applications": [
        "1. Reverse power rule for indefinite integrals",
        "2. Definite integral evaluation F(b) - F(a)",
        "3. Area under simple curves over [a, b]",
    ],
    "Linear Algebra and Eigenvalues": [
        "1. Row-echelon reduction, matrix rank, and consistency of AX = B",
        "2. Characteristic equation det(A - lambda I) = 0 and eigenvectors",
        "3. Cayley-Hamilton theorem and orthogonal diagonalization",
    ],
    "Multivariable and Vector Calculus": [
        "1. Partial derivatives, Euler's theorem, and Jacobians",
        "2. Maxima/minima (rt - s^2 test) and Lagrange multipliers",
        "3. Gradient, divergence, curl, and Green/Stokes/Gauss theorems",
    ],
    "Differential Equations and Vectors": [
        "1. Auxiliary equation C.F. and Particular Integral rules",
        "2. Cauchy-Euler equations and Variation of Parameters",
        "3. Vectors, dot/cross products, and 1D Heat/Wave PDEs",
    ],
    "Laplace and Fourier Transforms": [
        "1. Standard Laplace transforms and First Shifting theorem",
        "2. Inverse Laplace by partial fractions and convolution",
        "3. Fourier series even/odd symmetry and Z-transform pairs",
    ],
    "Numerical Methods and Complex Analysis": [
        "1. Bisection and Newton-Raphson iterative root finding",
        "2. Trapezoidal, Simpson's 1/3 integration, and RK4 ODE solver",
        "3. Cauchy-Riemann analytic functions and Residue theorem",
    ],
    "Discrete Mathematics and Distributions": [
        "1. Propositional logic equivalences, posets, and graph Euler formulas",
        "2. Linear recurrence relations and Pigeonhole principle",
        "3. Binomial, Poisson, and Normal distributions (Mean & Variance)",
    ],
    "Logarithms, Surds and Venn Diagrams": [
        "1. Laws of indices, surds, and conjugate rationalization",
        "2. Logarithm product, quotient, power, and change-of-base laws",
        "3. 2-set and 3-set Venn inclusion-exclusion problems",
    ],
    "Data Sufficiency and Cubes": [
        "1. Evaluating Statements I and II independently before combining",
        "2. Row order/ranking (overlap vs non-overlap)",
        "3. Painted cube faces and minimum cuts factorization",
    ],
    "Engineering Calculus and Special Functions": [
        "1. Leibniz nth-derivative theorem for products",
        "2. Taylor and Maclaurin series expansions",
        "3. Gamma, Beta functions, and Wallis integral reduction",
    ],
    "Engineering Statistics and Markov Chains": [
        "1. Least-squares curve fitting (line, parabola, exponential)",
        "2. Pearson correlation r and regression lines Y on X / X on Y",
        "3. Z-test, Student's t-test, Chi-square, and Markov stationary vectors",
    ],
    "Linear Word Problems": [
        "1. Place-value setup (10x + y, 100h + 10t + u) & digit-reversal equations",
        "2. Consecutive integer, coin denomination, and fixed + variable charge models",
        "3. Consistency check against integer bounds and division remainder rules",
    ],
    "Critical Reasoning and Logic": [
        "1. Coded inequalities priority chain & complementary Either/Or checks",
        "2. Input-Output positional/lexicographic machine passes",
        "3. Implicit assumptions, strong vs weak arguments, and truth-teller contradictions",
    ],
    "Discrete Structures and OR": [
        "1. Groups, subgroups, Lagrange's theorem, and modular rings/fields",
        "2. Graph handshaking, planarity, chromatic bounds, MST, and Dijkstra",
        "3. Linear programming Simplex tableau, duality, and VAM transportation",
    ],
}


@dataclass
class LearningStep:
    step_order: int
    topic: str
    step_kind: str  # "prerequisite_foundation" | "weak_topic_remediation" | "advancement"
    reason: str
    current_mastery: float
    current_status: str
    recommended_difficulty: str
    subskills: list[str] = field(default_factory=list)
    completed_subskills: int = 0
    dominant_mistake: str = ""


class ConceptGraph:
    """DAG wrapper backed by NetworkX when available, or pure-Python adjacency lists."""

    def __init__(self, edges: list[dict[str, Any]]) -> None:
        self.edges = list(edges)
        self.adj: dict[str, list[str]] = defaultdict(list)
        self.rev: dict[str, list[str]] = defaultdict(list)
        self.edge_notes: dict[tuple[str, str], str] = {}
        self.nodes: set[str] = set()
        self.nx_graph: Any = None

        try:
            import networkx as nx  # type: ignore

            g = nx.DiGraph()
            for e in self.edges:
                s, t = str(e["source_topic"]), str(e["target_topic"])
                g.add_edge(s, t, note=e.get("relationship_note", ""), weight=float(e.get("weight", 1.0)))
            self.nx_graph = g
        except ImportError:
            self.nx_graph = None

        for e in self.edges:
            s, t = str(e["source_topic"]), str(e["target_topic"])
            self.nodes.add(s)
            self.nodes.add(t)
            if t not in self.adj[s]:
                self.adj[s].append(t)
            if s not in self.rev[t]:
                self.rev[t].append(s)
            self.edge_notes[(s, t)] = str(e.get("relationship_note", ""))

    def ancestors(self, topic: str) -> list[str]:
        """Return prerequisite topics (direct + transitive) ordered from roots outward."""
        if self.nx_graph is not None and topic in self.nx_graph:
            import networkx as nx  # type: ignore

            anc = set(nx.ancestors(self.nx_graph, topic))
            order = [n for n in self.topological_order() if n in anc]
            return order

        visited: set[str] = set()
        q: deque[str] = deque(self.rev.get(topic, []))
        while q:
            curr = q.popleft()
            if curr in visited:
                continue
            visited.add(curr)
            for p in self.rev.get(curr, []):
                if p not in visited:
                    q.append(p)
        return [n for n in self.topological_order() if n in visited]

    def direct_prerequisites(self, topic: str) -> list[str]:
        return list(self.rev.get(topic, []))

    def descendants(self, topic: str) -> list[str]:
        """Return topics unlocked after `topic`."""
        if self.nx_graph is not None and topic in self.nx_graph:
            import networkx as nx  # type: ignore

            desc = set(nx.descendants(self.nx_graph, topic))
            return [n for n in self.topological_order() if n in desc]

        visited: set[str] = set()
        q: deque[str] = deque(self.adj.get(topic, []))
        while q:
            curr = q.popleft()
            if curr in visited:
                continue
            visited.add(curr)
            for nxt in self.adj.get(curr, []):
                if nxt not in visited:
                    q.append(nxt)
        return [n for n in self.topological_order() if n in visited]

    def topological_order(self) -> list[str]:
        """Kahn's algorithm for deterministic topological topic ordering."""
        if self.nx_graph is not None:
            try:
                import networkx as nx  # type: ignore

                return list(nx.lexicographical_topological_sort(self.nx_graph))
            except Exception:
                pass

        indeg: dict[str, int] = {n: 0 for n in self.nodes}
        for n in self.nodes:
            for tgt in self.adj.get(n, []):
                indeg[tgt] = indeg.get(tgt, 0) + 1
        ready = sorted([n for n, d in indeg.items() if d == 0])
        order: list[str] = []
        while ready:
            curr = ready.pop(0)
            order.append(curr)
            for nxt in sorted(self.adj.get(curr, [])):
                indeg[nxt] -= 1
                if indeg[nxt] == 0:
                    ready.append(nxt)
                    ready.sort()
        for n in sorted(self.nodes):
            if n not in order:
                order.append(n)
        return order

    def can_reach(self, start: str, goal: str) -> bool:
        if start == goal:
            return True
        visited: set[str] = set()
        q: deque[str] = deque([start])
        while q:
            curr = q.popleft()
            if curr == goal:
                return True
            if curr in visited:
                continue
            visited.add(curr)
            for nxt in self.adj.get(curr, []):
                if nxt not in visited:
                    q.append(nxt)
        return False


def build_concept_graph(db_path: Path | None = None) -> ConceptGraph:
    return ConceptGraph(list_concept_edges(db_path=db_path))


def would_create_cycle(source_topic: str, target_topic: str, db_path: Path | None = None) -> bool:
    src = source_topic.strip()
    tgt = target_topic.strip()
    if src.lower() == tgt.lower():
        return True
    graph = build_concept_graph(db_path=db_path)
    return graph.can_reach(tgt, src)


def add_prerequisite_edge(
    source_topic: str,
    target_topic: str,
    relationship_note: str = "",
    weight: float = 1.0,
    db_path: Path | None = None,
) -> tuple[bool, str]:
    """Add or update a concept prerequisite edge while preventing cyclic dependencies."""
    if would_create_cycle(source_topic, target_topic, db_path=db_path):
        return False, f"Rejected: adding `{source_topic} -> {target_topic}` would create a prerequisite cycle."
    save_concept_edge(source_topic, target_topic, relationship_note, weight, db_path=db_path)
    return True, f"Saved prerequisite link: `{source_topic}` -> `{target_topic}`."


def remove_prerequisite_edge(source_topic: str, target_topic: str, db_path: Path | None = None) -> bool:
    return delete_concept_edge(source_topic, target_topic, db_path=db_path)


def get_subskill_roadmap(topic: str) -> list[str]:
    if topic in SUBSKILL_ROADMAPS:
        return list(SUBSKILL_ROADMAPS[topic])
    return [
        f"1. Core definitions and formulas for {topic}",
        f"2. Easy worked examples and calculator checks in {topic}",
        f"3. Multi-step problem solving in {topic}",
    ]


def generate_learning_path(student_id: str, db_path: Path | None = None) -> dict[str, Any]:
    """Build a transparent, prerequisite-aware personalized learning path for `student_id`."""
    graph = build_concept_graph(db_path=db_path)
    mastery_map = get_student_mastery_map(student_id, db_path=db_path)
    attempts = get_student_attempts(student_id, db_path=db_path)
    activities = get_learning_activities(student_id, db_path=db_path)

    completed_by_topic: dict[str, set[str]] = defaultdict(set)
    for act in activities:
        if act.get("status") == "completed":
            completed_by_topic[act["topic"]].add(act.get("subtopic") or act.get("title") or "")

    # Identify dominant mistake per topic
    mistakes_by_topic: dict[str, Counter[str]] = defaultdict(Counter)
    for a in attempts:
        if not a.get("is_correct") and a.get("mistake_category"):
            mistakes_by_topic[a["topic"]][a["mistake_category"]] += 1

    weak_topics = [
        t
        for t, m in sorted(mastery_map.items(), key=lambda kv: kv[1]["mastery_score"])
        if float(m["mastery_score"]) < 60.0 or m["status"] in ("Learning",)
    ]

    steps: list[LearningStep] = []
    seen_topics: set[str] = set()

    def _add_step(topic: str, kind: str, reason: str) -> None:
        if topic in seen_topics:
            return
        seen_topics.add(topic)
        m = mastery_map.get(topic)
        score = float(m["mastery_score"]) if m else 0.0
        status = str(m["status"]) if m else "Not started"
        diff = str(m["current_difficulty"]) if m else "Easy"
        dom_mistake = ""
        if mistakes_by_topic.get(topic):
            dom_mistake = mistakes_by_topic[topic].most_common(1)[0][0]
        subskills = get_subskill_roadmap(topic)
        done_count = len([s for s in subskills if s in completed_by_topic.get(topic, set())])
        steps.append(
            LearningStep(
                step_order=len(steps) + 1,
                topic=topic,
                step_kind=kind,
                reason=reason,
                current_mastery=score,
                current_status=status,
                recommended_difficulty=diff,
                subskills=subskills,
                completed_subskills=done_count,
                dominant_mistake=dom_mistake,
            )
        )

    # 1. For each weak topic, schedule weak/unstarted prerequisites FIRST
    for wt in weak_topics:
        wt_score = float(mastery_map[wt]["mastery_score"])
        dom = mistakes_by_topic[wt].most_common(1)[0][0] if mistakes_by_topic.get(wt) else ""
        ancestors = graph.ancestors(wt)
        for prereq in ancestors:
            pm = mastery_map.get(prereq)
            pscore = float(pm["mastery_score"]) if pm else 0.0
            if pscore < 70.0:
                note = graph.edge_notes.get((prereq, wt), "Foundational dependency")
                _add_step(
                    prereq,
                    "prerequisite_foundation",
                    f"Prerequisite for `{wt}` (current mastery {wt_score:.1f}/100): {note}",
                )
        mistake_clause = f" Frequent error: {dom}." if dom else ""
        _add_step(
            wt,
            "weak_topic_remediation",
            f"Weak topic needing structured practice (mastery {wt_score:.1f}/100).{mistake_clause}",
        )

    # 2. If no weak topics yet (fresh learner or high performer), suggest topological starters / next topics
    if not steps:
        topo = graph.topological_order()
        for t in topo:
            m = mastery_map.get(t)
            if not m or float(m["mastery_score"]) < 75.0:
                prereqs = graph.direct_prerequisites(t)
                if not prereqs or all(float(mastery_map.get(p, {}).get("mastery_score", 0.0)) >= 45.0 for p in prereqs):
                    _add_step(
                        t,
                        "advancement",
                        "Recommended foundational or next-stage topic based on the concept dependency graph.",
                    )
            if len(steps) >= 5:
                break

    completed_activities = [a for a in activities if a.get("status") == "completed"]
    return {
        "student_id": student_id,
        "weak_topics": weak_topics,
        "steps": steps,
        "completed_activities_count": len(completed_activities),
        "completed_activities": completed_activities[:20],
        "graph_topics_count": len(graph.nodes),
    }


def build_concept_graph_dot(db_path: Path | None = None) -> str:
    """Return a clean Graphviz DOT string for Streamlit fallback / rendering."""
    edges = list_concept_edges(db_path=db_path)
    lines = [
        "digraph AptitudeConcepts {",
        '  rankdir="LR";',
        '  node [shape=box, style="rounded,filled", fillcolor="#F1F5F9", color="#334155", fontname="Sans", fontsize=11];',
        '  edge [color="#475569", arrowsize=0.8];',
    ]
    for e in edges:
        src = str(e["source_topic"]).replace('"', '\\"')
        tgt = str(e["target_topic"]).replace('"', '\\"')
        lines.append(f'  "{src}" -> "{tgt}";')
    lines.append("}")
    return "\n".join(lines)
