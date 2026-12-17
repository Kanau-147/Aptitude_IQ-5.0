"""Topic detection, strict 4-subject scope validation, knowledge-base cataloging, and deletion."""
from __future__ import annotations

import json
import re
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from core.clients import get_index, with_retry
from core.config import load_settings
from core.logging_utils import get_logger

logger = get_logger(__name__)

# Strict 4-category curriculum scope for AptitudeIQ
APPROVED_SUBJECTS: tuple[str, ...] = (
    "Quantitative Aptitude",
    "Logical Reasoning",
    "Verbal Aptitude",
    "Mathematics",
)

_SUBJECT_ALIAS_MAP: dict[str, str] = {
    "quantitative aptitude": "Quantitative Aptitude",
    "aptitude": "Quantitative Aptitude",
    "quant": "Quantitative Aptitude",
    "quantitative": "Quantitative Aptitude",
    "online aptitude tests": "Quantitative Aptitude",
    "logical reasoning": "Logical Reasoning",
    "reasoning": "Logical Reasoning",
    "verbal aptitude": "Verbal Aptitude",
    "verbal ability": "Verbal Aptitude",
    "verbal": "Verbal Aptitude",
    "mathematics": "Mathematics",
    "math": "Mathematics",
    "maths": "Mathematics",
    "class_9_10": "Mathematics",
    "puc_1": "Mathematics",
    "puc_2": "Mathematics",
    "engineering_math": "Mathematics",
    "engineering math": "Mathematics",
    "engineering mathematics": "Mathematics",
    "engineering": "Mathematics",
    "class 9-10 mathematics": "Mathematics",
    "1st puc mathematics": "Mathematics",
    "2nd puc mathematics": "Mathematics",
}

_LEGACY_PINECONE_SUBJECTS: dict[str, list[str]] = {
    "Quantitative Aptitude": ["Quantitative Aptitude", "aptitude", "Aptitude", "Online Aptitude Tests"],
    "Logical Reasoning": ["Logical Reasoning", "reasoning"],
    "Verbal Aptitude": ["Verbal Aptitude", "Verbal Ability", "verbal"],
    "Mathematics": ["Mathematics", "class_9_10", "puc_1", "puc_2", "engineering_math"],
}

_DISALLOWED_SUBJECT_LABELS: frozenset[str] = frozenset(
    {
        "physics",
        "chemistry",
        "biology",
        "history",
        "geography",
        "science",
        "general science",
        "extra_subjects",
        "extra subjects",
        "civics",
        "economics",
        "computer science",
        "engineering",
        "medicine",
        "literature",
    }
)

# Curated keyword rules for pre-retrieval topic & canonical 4-subject classification
TOPIC_RULES: list[tuple[str, str, tuple[str, ...]]] = [
    # Quantitative Aptitude
    (
        "Simple and Compound Interest",
        "Quantitative Aptitude",
        ("compound interest", "simple interest", "compounded", "annum", "principal", "si ", "ci "),
    ),
    (
        "Profit and Loss",
        "Quantitative Aptitude",
        ("cost price", "selling price", "profit", "loss", "marked price", "discount", "gain"),
    ),
    (
        "Pipes and Cisterns",
        "Quantitative Aptitude",
        ("pipe", "pipes", "cistern", "tank", "empties", "inlet", "outlet"),
    ),
    (
        "Time and Work",
        "Quantitative Aptitude",
        (
            "piece of work",
            "working together",
            "days alone",
            "man-days",
            "efficiency",
            "finish a work",
            "complete a job",
            "complete a task",
            "maintenance break",
            "stops working",
            "works continuously",
            "duty cycle",
            "non-defective",
            "defective",
            "production cycle",
            "hourly rate",
        ),
    ),
    (
        "Problems on Trains",
        "Quantitative Aptitude",
        ("train", "pole", "platform", "passes a bridge", "crosses a bridge"),
    ),
    (
        "Time, Speed and Distance",
        "Quantitative Aptitude",
        ("km/h", "m/s", "stream", "boat", "upstream", "downstream", "relative speed", "average speed", "cyclist", "distance", "speed"),
    ),
    (
        "Percentages",
        "Quantitative Aptitude",
        ("percentage", "percent", "% of", "increased by", "decreased by", "successive", "marks out of"),
    ),
    (
        "Ratio and Proportion",
        "Quantitative Aptitude",
        ("ratio", "proportion", "mean proportional", "fourth proportional", "shares", "smaller share", "larger share"),
    ),
    (
        "Mixtures and Allegations",
        "Quantitative Aptitude",
        ("mixture", "alligation", "allegation", "milk and water", "alloy"),
    ),
    (
        "Averages",
        "Quantitative Aptitude",
        ("average", "mean of", "arithmetic mean", "excluded", "included"),
    ),
    (
        "Permutations and Combinations",
        "Quantitative Aptitude",
        ("ways", "arrange", "committee", "permutation", "combination", "ncr", "npr", "distinct words"),
    ),
    (
        "Probability",
        "Quantitative Aptitude",
        (
            "probability",
            "dice",
            "coin",
            "deck",
            "cards",
            "drawn at random",
            "randomly selected",
            "non-defective",
            "defective",
            "exactly 2",
            "at least one",
            "chances",
        ),
    ),
    (
        "HCF and LCM",
        "Quantitative Aptitude",
        ("hcf", "lcm", "gcd", "greatest number that divides", "least number divisible", "leaves a remainder", "production cycles"),
    ),
    (
        "Number System & Fractions",
        "Quantitative Aptitude",
        (
            "divisible",
            "divisibility",
            "prime factor",
            "unit digit",
            "bodmas",
            "fraction",
            "simplification",
            "two-digit",
            "three-digit",
            "hundreds digit",
            "tens digit",
            "units digit",
            "digits are reversed",
            "digits reversed",
            "sum of its digits",
            "difference between its digits",
            "quotient",
            "remainder",
        ),
    ),
    (
        "Logarithms, Surds and Venn Diagrams",
        "Quantitative Aptitude",
        ("logarithm", "log_", "log10", "surd", "rationalize", "venn diagram", "indices", "exponents"),
    ),
    (
        "Clocks and Calendars",
        "Quantitative Aptitude",
        ("clock", "hands", "minute hand", "hour hand", "calendar", "day of the week", "leap year"),
    ),
    (
        "Stocks, Shares and Races",
        "Quantitative Aptitude",
        ("stock", "share", "dividend", "brokerage", "race", "beat", "head start", "true discount", "banker", "yield"),
    ),
    (
        "Ages",
        "Quantitative Aptitude",
        ("age", "years ago", "years hence", "present age"),
    ),
    (
        "Mensuration",
        "Quantitative Aptitude",
        ("mensuration", "surface area", "lateral area", "volume of", "cylinder", "cone", "sphere", "cuboid", "frustum", "heron"),
    ),
    (
        "Linear Word Problems",
        "Quantitative Aptitude",
        ("coins", "denomination", "consecutive", "fixed charge", "excess", "shortage", "two-digit", "three-digit", "hundreds digit", "tens digit", "units digit", "digits reversed"),
    ),
    (
        "General Solving Strategies",
        "Quantitative Aptitude",
        ("all possible ways", "different ways", "multiple ways", "alternate method", "another method", "shortcut trick", "option elimination", "back substitution", "lcm method"),
    ),
    (
        "Data Interpretation",
        "Quantitative Aptitude",
        ("table", "bar chart", "pie chart", "data interpretation", "line graph"),
    ),
    # Logical Reasoning
    (
        "Data Sufficiency and Cubes",
        "Logical Reasoning",
        ("statement i", "statement ii", "data sufficiency", "cube painted", "minimum cuts", "order and ranking", "from the left", "from the right"),
    ),
    (
        "Number Series",
        "Logical Reasoning",
        ("next number", "next term", "missing number", "series", "pattern"),
    ),
    (
        "Alphabet Series",
        "Logical Reasoning",
        ("alphabet series", "missing letter", "next letter"),
    ),
    (
        "Critical Reasoning and Logic",
        "Logical Reasoning",
        (
            "coded inequality",
            "either/or",
            "input-output",
            "machine rearrangement",
            "assumption",
            "implicit",
            "course of action",
            "argument",
            "cause and effect",
            "truth-teller",
            "liar",
            "knights and knaves",
            "clock gains",
            "clock loses",
            "water image",
            "mirror image",
        ),
    ),
    (
        "Logical Reasoning",
        "Logical Reasoning",
        (
            "coded",
            "coding",
            "code language",
            "direction",
            "facing",
            "north",
            "south",
            "east",
            "west",
            "blood relation",
            "father",
            "mother",
            "pointing to",
            "syllogism",
            "statement",
            "conclusion",
            "seating arrangement",
            "ranking",
            "analogy",
            "odd one out",
        ),
    ),
    # Verbal Aptitude
    (
        "Verbal Ability",
        "Verbal Aptitude",
        (
            "synonym",
            "antonym",
            "idiom",
            "sentence correction",
            "error detection",
            "grammar",
            "vocabulary",
            "spelling",
            "reading comprehension",
            "para jumble",
            "fill in the blank",
            "sentence completion",
            "critical reasoning",
            "verbal analogy",
        ),
    ),
    # Mathematics
    (
        "Arithmetic Progressions",
        "Mathematics",
        ("arithmetic progression", "ap ", "ap:", "common difference", "nth term", "sum of first", "15th term", "10th term"),
    ),
    (
        "Quadratic Equations",
        "Mathematics",
        ("quadratic", "roots of", "discriminant", "equal real roots", "alpha", "beta", "x^2"),
    ),
    (
        "Linear Equations",
        "Mathematics",
        ("linear equation", "simultaneous equations", "system of equations"),
    ),
    (
        "Coordinate Geometry",
        "Mathematics",
        ("distance between", "midpoint", "section formula", "collinear", "coordinates", "slope of line"),
    ),
    (
        "Geometry",
        "Mathematics",
        ("triangle", "circle", "chord", "parallelogram", "polygon", "interior angle", "pythagoras"),
    ),
    (
        "Trigonometry and Heights and Distances",
        "Mathematics",
        ("sin", "cos", "tan", "angle of elevation", "angle of depression", "tower", "shadow", "trigonometric"),
    ),
    (
        "Sets, Relations and Functions",
        "Mathematics",
        ("subset", "cartesian product", "domain", "range", "equivalence relation", "bijective"),
    ),
    (
        "Complex Numbers and Binomial Theorem",
        "Mathematics",
        ("complex number", "iota", "modulus", "conjugate", "binomial", "coefficient of x"),
    ),
    (
        "Limits and Derivatives",
        "Mathematics",
        ("limit", "lim ", "derivative", "differentiate", "dy/dx", "f'(x)", "tangent"),
    ),
    (
        "Matrices and Determinants",
        "Mathematics",
        ("matrix", "matrices", "determinant", "inverse of matrix", "transpose", "adjoint"),
    ),
    (
        "Integrals and Applications",
        "Mathematics",
        ("integral", "integrate", "definite integral", "area bounded", "area under", "antiderivative"),
    ),
    (
        "Differential Equations and Vectors",
        "Mathematics",
        ("differential equation", "order and degree", "vector", "dot product", "cross product", "direction cosines", "complementary function", "particular integral", "cauchy-euler", "heat equation", "wave equation"),
    ),
    (
        "Linear Algebra and Eigenvalues",
        "Mathematics",
        ("eigenvalue", "eigenvector", "cayley-hamilton", "echelon", "rank of matrix", "nullity", "diagonaliz", "trace of matrix", "characteristic equation"),
    ),
    (
        "Multivariable and Vector Calculus",
        "Mathematics",
        ("partial derivative", "jacobian", "euler's theorem", "lagrange multiplier", "double integral", "triple integral", "gradient", "divergence", "curl", "directional derivative", "stokes", "gauss divergence", "green's theorem", "solenoidal", "irrotational"),
    ),
    (
        "Laplace and Fourier Transforms",
        "Mathematics",
        ("laplace transform", "inverse laplace", "convolution theorem", "unit step", "heaviside", "fourier series", "fourier transform", "z-transform", "first shifting"),
    ),
    (
        "Numerical Methods and Complex Analysis",
        "Mathematics",
        ("newton-raphson", "bisection method", "regula falsi", "simpson", "trapezoidal", "runge-kutta", "lagrange interpolation", "cauchy-riemann", "analytic function", "harmonic conjugate", "residue theorem"),
    ),
    (
        "Discrete Mathematics and Distributions",
        "Mathematics",
        ("tautology", "contradiction", "quantifier", "propositional logic", "hasse diagram", "poset", "pigeonhole", "recurrence relation", "eulerian", "hamiltonian", "poisson distribution", "normal distribution", "binomial distribution", "random variable"),
    ),
    (
        "Engineering Calculus and Special Functions",
        "Mathematics",
        ("gamma function", "beta function", "wallis", "leibniz theorem", "maclaurin", "taylor series", "nth derivative"),
    ),
    (
        "Engineering Statistics and Markov Chains",
        "Mathematics",
        ("karl pearson", "correlation coefficient", "regression", "rank correlation", "spearman", "t-test", "z-test", "chi-square", "markov", "transition matrix", "least squares"),
    ),
    (
        "Discrete Structures and OR",
        "Mathematics",
        (
            "lagrange's theorem",
            "subgroup",
            "order of group",
            "abelian",
            "cyclic group",
            "ring",
            "field",
            "chromatic number",
            "bipartite",
            "cayley",
            "spanning tree",
            "kruskal",
            "prim's",
            "dijkstra",
            "handshaking",
            "simplex",
            "duality",
            "vogel",
            "transportation problem",
            "north-west corner",
        ),
    ),
    (
        "Statistics",
        "Mathematics",
        ("standard deviation", "variance", "median", "mode", "frequency distribution"),
    ),
]

TOPIC_TO_SUBJECT: dict[str, str] = {topic: subj for topic, subj, _ in TOPIC_RULES}
TOPIC_TO_SUBJECT.update(
    {
        "Simple Interest": "Quantitative Aptitude",
        "Compound Interest": "Quantitative Aptitude",
        "Stocks and Shares": "Quantitative Aptitude",
        "Trigonometry": "Mathematics",
        "Integrals": "Mathematics",
        "Problems on Ages and Data Interpretation": "Quantitative Aptitude",
        "Algebra": "Mathematics",
        "Arithmetic": "Quantitative Aptitude",
        "Calculus (Limits / Derivatives / Integrals)": "Mathematics",
    }
)

# Backwards-compatible set including legacy Pinecone tags + canonical subjects
CORE_SUBJECT_CATEGORIES = {
    "Quantitative Aptitude",
    "Logical Reasoning",
    "Verbal Aptitude",
    "Mathematics",
    "aptitude",
    "reasoning",
    "verbal",
    "Aptitude",
    "Verbal Ability",
    "Logical Reasoning",
    "Online Aptitude Tests",
    "class_9_10",
    "puc_1",
    "puc_2",
    "engineering_math",
}

_OUT_OF_SCOPE_PATTERNS: list[tuple[str, tuple[str, ...]]] = [
    (
        "Physics",
        (
            "quantum tunneling",
            "semiconductor",
            "ohm's law",
            "ohms law",
            "newton's law",
            "newtons law",
            "newton's second law",
            "kinetic energy",
            "potential energy",
            "harmonic motion",
            "wavelength",
            "thermodynamics",
            "magnetic field",
            "electric circuit",
            "refraction",
            "snell's law",
            "projectile motion",
            "gravitational force",
            "relativity",
        ),
    ),
    (
        "Chemistry",
        (
            "molarity",
            "molality",
            "enthalpy",
            "periodic table",
            "covalent bond",
            "ionic bond",
            "stoichiometry",
            "chemical equation",
            "oxidation number",
            "liquid nitrogen",
            "boiling point",
            "atomic number",
            "valency",
            "organic chemistry",
            "hydrocarbon",
        ),
    ),
    (
        "Biology",
        (
            "photosynthesis",
            "mitochondria",
            "chlorophyll",
            "dna replication",
            "cell division",
            "mitosis",
            "meiosis",
            "genetics",
            "enzyme",
            "ecosystem",
            "influenza",
            "symptoms of",
            "human heart",
            "respiration in plants",
        ),
    ),
    (
        "History / Geography / Humanities",
        (
            "treaty of versailles",
            "world war",
            "mughal empire",
            "french revolution",
            "industrial revolution",
            "capital city of",
            "major rivers",
            "fifa world cup",
            "mona lisa",
            "shakespeare",
            "hamlet",
            "maslow's hierarchy",
            "tourist destinations",
        ),
    ),
    (
        "Programming / General Tech / Lifestyle",
        (
            "flask rest api",
            "sqlalchemy",
            "docker compose",
            "kubernetes",
            "tcp and udp",
            "blockchain",
            "proof-of-stake",
            "recipe for",
            "masala dosa",
            "cover letter",
            "tune guitar",
            "portrait photography",
        ),
    ),
]


@dataclass(frozen=True)
class ScopeCheckResult:
    allowed: bool
    subject: str
    topic: str
    reason: str = ""


def normalize_subject(raw_subject: str | None, topic: str = "") -> str:
    """Normalize a subject label into one of the 4 canonical AptitudeIQ subjects, or '' if disallowed/unknown."""
    s = (raw_subject or "").strip()
    low = s.lower()
    if low in _DISALLOWED_SUBJECT_LABELS:
        return ""
    if low in _SUBJECT_ALIAS_MAP:
        return _SUBJECT_ALIAS_MAP[low]

    if topic:
        t_clean = topic.strip()
        if t_clean in TOPIC_TO_SUBJECT:
            return TOPIC_TO_SUBJECT[t_clean]
        detected = detect_topic(t_clean)
        if detected["matched_keywords"] and detected["subject"] in APPROVED_SUBJECTS:
            return detected["subject"]

    if s in APPROVED_SUBJECTS:
        return s
    return ""


def is_approved_subject(raw_subject: str | None, topic: str = "") -> bool:
    return normalize_subject(raw_subject, topic=topic) in APPROVED_SUBJECTS


def subject_filter_values(canonical_subject: str) -> list[str]:
    """Return canonical + legacy Pinecone subject metadata tags for backward-compatible filtering."""
    norm = normalize_subject(canonical_subject) or canonical_subject
    return list(_LEGACY_PINECONE_SUBJECTS.get(norm, [norm]))


def detect_topic(question: str) -> dict[str, Any]:
    """Detect probable primary topic, canonical subject category, and matched keywords before retrieval."""
    lowered = f" {question.lower()} "
    best_topic = "General Aptitude / Mathematics"
    best_subject = "Quantitative Aptitude"
    best_hits: list[str] = []

    for topic, subject, keywords in TOPIC_RULES:
        hits = [kw.strip() for kw in keywords if kw in lowered]
        if len(hits) > len(best_hits):
            best_hits = hits
            best_topic = topic
            best_subject = subject

    if not best_hits and re.search(r"\b(dx|dy/dx|integrate|differentiate|lim)\b", lowered):
        best_topic = "Limits and Derivatives"
        best_subject = "Mathematics"

    return {
        "topic": best_topic,
        "subject": best_subject,
        "matched_keywords": best_hits,
    }


def detect_topics(question: str, limit: int = 4) -> list[dict[str, Any]]:
    """Return all matching topics ranked by keyword hits so multi-topic questions retrieve every needed formula."""
    lowered = f" {question.lower()} "
    matches: list[dict[str, Any]] = []
    for topic, subject, keywords in TOPIC_RULES:
        hits = [kw.strip() for kw in keywords if kw in lowered]
        if hits:
            matches.append({"topic": topic, "subject": subject, "matched_keywords": hits})
    matches.sort(key=lambda x: len(x["matched_keywords"]), reverse=True)
    if not matches:
        matches.append(detect_topic(question))
    return matches[:limit]


def check_subject_scope(
    text: str,
    *,
    explicit_subject: str = "",
    explicit_topic: str = "",
) -> ScopeCheckResult:
    """Enforce AptitudeIQ's strict 4-subject scope (Quantitative Aptitude, Logical Reasoning, Verbal Aptitude, Mathematics)."""
    if explicit_subject and explicit_subject.strip().lower() not in ("", "all", "general", "uploaded"):
        if explicit_subject.strip().lower() in _DISALLOWED_SUBJECT_LABELS:
            return ScopeCheckResult(
                allowed=False,
                subject="",
                topic=explicit_topic or explicit_subject,
                reason=(
                    f"Subject '{explicit_subject}' is outside AptitudeIQ's supported scope. "
                    f"Only {', '.join(APPROVED_SUBJECTS)} are supported."
                ),
            )
        norm = normalize_subject(explicit_subject, topic=explicit_topic or text)
        if not norm:
            return ScopeCheckResult(
                allowed=False,
                subject="",
                topic=explicit_topic or explicit_subject,
                reason=(
                    f"Subject '{explicit_subject}' is not one of the four supported categories: "
                    f"{', '.join(APPROVED_SUBJECTS)}."
                ),
            )

    if explicit_topic and any(w in explicit_topic.lower() for w in ("physics", "chemistry", "biology", "history", "geography")):
        return ScopeCheckResult(
            allowed=False,
            subject="",
            topic=explicit_topic,
            reason=f"Topic '{explicit_topic}' is outside Quantitative Aptitude, Logical Reasoning, Verbal Aptitude, and Mathematics.",
        )

    detected = detect_topic(f"{explicit_topic} {text}".strip())
    lowered = f" {text.lower()} "

    for domain_label, patterns in _OUT_OF_SCOPE_PATTERNS:
        if any(pat in lowered for pat in patterns):
            # Allow genuine math/aptitude overlap only if strong math/aptitude keywords matched cleanly
            if len(detected["matched_keywords"]) >= 2 and domain_label == "Physics":
                continue
            return ScopeCheckResult(
                allowed=False,
                subject="",
                topic=domain_label,
                reason=(
                    f"This query appears related to {domain_label}, which is outside AptitudeIQ's curriculum scope. "
                    "AptitudeIQ supports only Quantitative Aptitude, Logical Reasoning, Verbal Aptitude, and Mathematics."
                ),
            )

    resolved_subject = normalize_subject(explicit_subject, topic=explicit_topic or detected["topic"]) or detected["subject"]
    resolved_topic = explicit_topic.strip() or detected["topic"]
    return ScopeCheckResult(allowed=True, subject=resolved_subject, topic=resolved_topic)


def load_verification_registry() -> dict[str, dict[str, Any]]:
    """Load teacher-verification status per knowledge-base file.

    Never automatically marks AI-generated notes as teacher-verified.
    """
    s = load_settings()
    if not s.verification_file.exists():
        return {}
    try:
        return json.loads(s.verification_file.read_text(encoding="utf-8"))
    except Exception:
        return {}


def save_verification_registry(registry: dict[str, dict[str, Any]]) -> None:
    s = load_settings()
    s.verification_file.parent.mkdir(parents=True, exist_ok=True)
    s.verification_file.write_text(json.dumps(registry, indent=2, ensure_ascii=False), encoding="utf-8")


def set_note_verification(source_name: str, verified: bool, reviewer: str = "", notes: str = "") -> dict[str, Any]:
    """Record explicit teacher verification (or mark unverified) for a knowledge-base document."""
    registry = load_verification_registry()
    entry = {
        "verified": bool(verified),
        "reviewer": reviewer.strip() if verified else "",
        "reviewed_at": datetime.now().strftime("%Y-%m-%d %H:%M") if verified else "",
        "notes": notes.strip(),
    }
    registry[source_name] = entry
    save_verification_registry(registry)
    return entry


def is_note_verified(source_name: str) -> bool:
    registry = load_verification_registry()
    return bool(registry.get(source_name, {}).get("verified", False))


def build_catalog(index: Any | None = None) -> dict[str, Any]:
    """Scan Pinecone metadata to build a topic & source document catalogue."""
    s = load_settings()
    idx = index or get_index()
    ns = s.pinecone_namespace

    all_ids: list[str] = []
    for page in idx.list(namespace=ns):
        all_ids.extend(getattr(i, "id", i) for i in page)

    topics: dict[str, int] = {}
    subjects: dict[str, int] = {}
    sources: dict[str, dict[str, Any]] = {}
    curated_count = 0
    bank_count = 0

    for k in range(0, len(all_ids), 100):
        batch_ids = all_ids[k : k + 100]
        fetched = with_retry(lambda ids=batch_ids: idx.fetch(ids=ids, namespace=ns), operation="pinecone.fetch")
        vectors = getattr(fetched, "vectors", {}) or {}
        for vid, vec in vectors.items():
            md = getattr(vec, "metadata", None) or {}
            topic = str(md.get("topic") or "Uncategorized")
            raw_subj = str(md.get("subject") or "")
            subject = normalize_subject(raw_subj, topic=topic) or raw_subj or "Quantitative Aptitude"
            topics[topic] = topics.get(topic, 0) + 1
            subjects[subject] = subjects.get(subject, 0) + 1

            if "chunk" in md or md.get("record_type") == "curated_note":
                curated_count += 1
                src = str(md.get("source") or f"{topic}.md")
                info = sources.setdefault(
                    src,
                    {
                        "source": src,
                        "topic": topic,
                        "subject": subject,
                        "chunks": 0,
                        "verified": bool(md.get("verified", False)) or is_note_verified(src),
                    },
                )
                info["chunks"] += 1
            else:
                bank_count += 1

    catalog = {
        "updated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "total": len(all_ids),
        "curated_chunks": curated_count,
        "question_bank_records": bank_count,
        "topics": dict(sorted(topics.items(), key=lambda x: (-x[1], x[0]))),
        "subjects": dict(sorted(subjects.items(), key=lambda x: (-x[1], x[0]))),
        "sources": dict(sorted(sources.items())),
    }
    s.catalog_file.parent.mkdir(parents=True, exist_ok=True)
    s.catalog_file.write_text(json.dumps(catalog, indent=2, ensure_ascii=False), encoding="utf-8")
    return catalog


def load_catalog() -> dict[str, Any] | None:
    s = load_settings()
    if not s.catalog_file.exists():
        return None
    try:
        return json.loads(s.catalog_file.read_text(encoding="utf-8"))
    except Exception:
        return None


def categories(catalog: dict[str, Any]) -> dict[str, int]:
    """Return topic-wise record counts from a catalog."""
    return dict(catalog.get("topics") or {})


def delete_source(source_name: str, index: Any | None = None) -> int:
    """Safely delete all Pinecone vectors belonging to `source_name` without affecting other documents."""
    if not source_name or not source_name.strip():
        raise ValueError("Source document name cannot be empty.")

    s = load_settings()
    idx = index or get_index()
    ns = s.pinecone_namespace

    matching_ids: list[str] = []
    for page in idx.list(namespace=ns):
        page_ids = [getattr(i, "id", i) for i in page]
        if not page_ids:
            continue
        fetched = with_retry(lambda ids=page_ids: idx.fetch(ids=ids, namespace=ns), operation="pinecone.fetch")
        vectors = getattr(fetched, "vectors", {}) or {}
        for vid, vec in vectors.items():
            md = getattr(vec, "metadata", None) or {}
            if md.get("source") == source_name:
                matching_ids.append(vid)

    for k in range(0, len(matching_ids), 200):
        chunk_ids = matching_ids[k : k + 200]
        with_retry(lambda ids=chunk_ids: idx.delete(ids=ids, namespace=ns), operation="pinecone.delete")

    # Update cached catalog if present
    cat = load_catalog()
    if cat and source_name in cat.get("sources", {}):
        removed = cat["sources"].pop(source_name)
        cat["total"] = max(0, int(cat.get("total", 0)) - int(removed.get("chunks", 0)))
        cat["curated_chunks"] = max(0, int(cat.get("curated_chunks", 0)) - int(removed.get("chunks", 0)))
        s.catalog_file.write_text(json.dumps(cat, indent=2, ensure_ascii=False), encoding="utf-8")

    logger.info("Deleted %d vectors for source '%s'", len(matching_ids), source_name)
    return len(matching_ids)
