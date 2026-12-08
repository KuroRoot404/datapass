"""DataPass engine: pure functions, no database and no web code.

This is a line-by-line port of reference/prototype/engine.js. The golden tests in
tests/test_golden.py check that both give the same answers on the same inputs.
Formulas: see section 6 of the design spec. Parameters: config.json.
"""
from __future__ import annotations

import math
import re
from dataclasses import dataclass, field, replace
from typing import Callable, Dict, List, Optional, Sequence

from .config import CONFIG

DIF, DIAG, MAS, ST, SM, TUT, RUB = (CONFIG[k] for k in
                                    ("difficulty", "diagnostic", "mastery", "states", "sm2", "tutor", "rubric"))


def js_round(x: float) -> int:
    """JavaScript Math.round (halves go up). Python's round() sends halves to the even number."""
    return math.floor(x + 0.5)


# ---------------------------------------------------------------- item difficulty
def item_difficulty(level: float, n: int, errors: int) -> float:
    """Posterior-mean shrinkage of the stated level toward 1 + 3 x observed error rate."""
    if not n:
        return level
    e = errors / n
    w = n / (n + DIF["k_shrink"])
    return w * (1 + 3 * e) + (1 - w) * level


# ---------------------------------------------------------------- diagnostic (1PL)
def logistic(theta: float, d: float) -> float:
    return 1 / (1 + math.exp(-DIAG["slope"] * (theta - d)))


@dataclass
class CompState:
    theta: float = DIAG["theta_start"]
    info: float = 0.0          # Fisher information accumulated so far
    n: int = 0                 # items answered in this competency
    used: List[str] = field(default_factory=list)   # sections already used
    done: bool = False


def new_diag(comps: Sequence[str]) -> Dict[str, CompState]:
    return {c: CompState() for c in comps}


def se(c: CompState) -> float:
    return 1 / math.sqrt(c.info) if c.info > 0 else math.inf


def update_diag(state: Dict[str, CompState], comp: str, d: float, y: int, section_id: str) -> Dict[str, CompState]:
    """Return a new state after answer y (1 correct, 0 wrong) to an item of difficulty d."""
    c = state[comp]
    p, j = logistic(c.theta, d), c.n
    theta = min(4.5, max(0.5, c.theta + (DIAG["step"] / (1 + j)) * (y - p)))
    info = c.info + DIAG["slope"] ** 2 * p * (1 - p)
    nc = CompState(theta=theta, info=info, n=j + 1, used=c.used + [section_id])
    nc.done = nc.n >= DIAG["max_items"] or (nc.n >= DIAG["min_items"] and se(nc) < DIAG["se_stop"])
    return {**state, comp: nc}


@dataclass
class DiagItem:
    """What the diagnostic needs to know about an item."""
    id: str
    comp: str
    section: str
    role: str
    level: int


def next_diag_item(state: Dict[str, CompState], items: Sequence[DiagItem],
                   diff_of: Callable[[DiagItem], float]):
    """Pick the open competency with the largest SE, then the unused item closest to theta.

    Returns (comp, item) or None when every competency is done.
    """
    open_ = [k for k in state if not state[k].done]
    if not open_:
        return None
    open_.sort(key=lambda k: (-se(state[k]), state[k].n, k))
    comp = open_[0]
    c = state[comp]
    pool = [it for it in items if it.comp == comp and it.role == "practice"]
    best, best_score = None, math.inf
    for it in pool:
        if it.section in c.used:
            continue
        s = abs(diff_of(it) - c.theta)
        if s < best_score - 1e-9:
            best, best_score = it, s
    if best is None:  # every section already used: allow reuse with a penalty of 1
        for it in pool:
            s = abs(diff_of(it) - c.theta) + 1
            if s < best_score:
                best, best_score = it, s
    return (comp, best) if best else None


def level_of(theta: float) -> int:
    return min(4, max(1, js_round(theta)))


# ---------------------------------------------------------------- mastery and states
@dataclass
class Evidence:
    item: str
    ok: bool
    hint: bool = False
    transfer: bool = False


def mastery(ev: Sequence[Evidence]) -> Optional[float]:
    """Latest 20 answers; the last 8 weigh 70%, the 12 before them 30%."""
    if not ev:
        return None
    last = list(ev)[-MAS["window"]:]
    recent, older = last[-MAS["recent"]:], last[:-MAS["recent"]]
    mean = lambda a: sum(1 for e in a if e.ok) / len(a)
    w = MAS["recent_weight"]
    return w * mean(recent) + (1 - w) * mean(older) if older else mean(recent)


def section_state(ev: Sequence[Evidence]) -> dict:
    if not ev:
        return {"key": "discovery", "label": "Discovery"}
    m = mastery(ev)
    distinct = len({e.item for e in ev if e.ok})
    checks = {"score": m >= ST["ready"], "distinct": distinct >= 2,
              "hintFree": any(e.ok and not e.hint for e in ev),
              "transfer": any(e.ok and e.transfer for e in ev)}
    if all(checks.values()):
        return {"key": "ready", "label": "Ready", "m": m, "checks": checks}
    if m >= ST["almost"]:
        return {"key": "almost", "label": "Almost ready", "m": m, "checks": checks}
    if len(ev) >= 3 and m < ST["consolidate"]:
        return {"key": "consolidate", "label": "Needs consolidation", "m": m, "checks": checks}
    return {"key": "training", "label": "In training", "m": m, "checks": checks}


# ---------------------------------------------------------------- SM-2
@dataclass
class Review:
    ef: float = SM["ef_start"]
    interval: int = 0
    reps: int = 0
    due: int = 0      # a day number (e.g. date.toordinal())


def sm2(rev: Optional[Review], q: int, today: int) -> Review:
    """q: 1 = wrong, 3 = hard, 4 = good, 5 = easy."""
    r = replace(rev) if rev else Review()
    if q < 3:
        r.reps, r.interval = 0, 1
    else:
        r.reps += 1
        r.interval = 1 if r.reps == 1 else 6 if r.reps == 2 else js_round(r.interval * r.ef)
    r.ef = min(SM["ef_max"], max(SM["ef_min"], r.ef + 0.1 - (5 - q) * (0.08 + 0.02 * (5 - q))))
    r.due = today + r.interval
    return r


# ---------------------------------------------------------------- grading
_NUM = re.compile(r"^\s*[+-]?(\d+\.?\d*|\.\d+)([eE][+-]?\d+)?")


def _parse_float(s: str) -> Optional[float]:
    """Like JavaScript parseFloat: reads the leading number and ignores the rest."""
    m = _NUM.match(s)
    return float(m.group(0)) if m else None


def grade_item(item, answer) -> dict:
    """item: a schema.Item. answer: option index (mcq) or text/number (num)."""
    if item.type == "mcq":
        opts = item.options or []
        o = opts[answer] if isinstance(answer, int) and 0 <= answer < len(opts) else None
        return {"ok": bool(o and o.ok), "mis": (o.mis if o and not o.ok else None)}
    v = _parse_float(str(answer).replace(",", ".", 1).replace("%", "", 1))
    if v is None:
        return {"ok": False, "mis": None, "invalid": True}
    tol = item.tol or 0.01
    if abs(v - item.answer) <= tol * max(1, abs(item.answer)):
        return {"ok": True, "mis": None}
    for w in item.wrong:
        if abs(v - w.v) <= (w.tol or 0.01) * max(1, abs(w.v)):
            return {"ok": False, "mis": w.mis}
    return {"ok": False, "mis": None}


def grade_interpretation(task, text: str) -> dict:
    """Explainable rubric: 60 points for required elements, 20 for length, 20 for no misconception phrases."""
    t = (text or "").lower()
    words = len(re.findall(r"[a-z0-9.%±-]+", t))
    per = RUB["elements_points"] / len(task.elements)
    elements = [{"label": e.label, "section": e.section, "hit": bool(re.search(e.re, t, re.I))} for e in task.elements]
    elem_pts = sum(1 for e in elements if e["hit"]) * per
    lo, hi = RUB["min_words"], RUB["max_words"]
    len_pts = RUB["length_points"] if lo <= words <= hi else RUB["length_points"] // 2 if words >= 12 else 0
    mis_found = [m.mis for m in task.misconceptions if re.search(m.re, t, re.I)]
    mis_pts = max(0, RUB["misconception_points"] - 10 * len(mis_found))
    return {"score": js_round(elem_pts + len_pts + mis_pts), "words": words, "elements": elements,
            "elemPts": js_round(elem_pts), "lenPts": len_pts, "misPts": mis_pts, "misFound": mis_found}


# ---------------------------------------------------------------- extractive tutor (BM25)
STOP = set(("a an the of to in on for and or is are be by with what how why when do does did i my me we it its "
            "this that as at from can should would which who whom vs versus than then there their about into if "
            "not no yes you your much many get use using explain mean").split())


def tokenize(s: str) -> List[str]:
    s = (s or "").lower()
    s = re.sub(r"p[\s-]?values?", "p-value", s)
    s = re.sub(r"r[\s-]?squared|r²", "r-squared", s)
    s = re.sub(r"z[\s-]?scores?", "z-score", s)
    return re.findall(r"[a-z0-9][a-z0-9-]*", s)


def stem(w: str) -> str:
    return re.sub(r"(ing|ed|es|s)$", "", w, count=1) if len(w) > 4 else w


def _dedupe(xs):
    return list(dict.fromkeys(xs))


_KEEP_MEAN = re.compile(r"\b(the|a|sample|population|group) mean\b|\bmean (of|and|vs|versus|or)\b|\bmean\b.*\bmedian\b", re.I)


def normalise_query(q: str, synonyms: Dict[str, List[str]]) -> List[str]:
    raw = tokenize(q)
    keep_mean = bool(_KEEP_MEAN.search(q))
    toks = [w for w in raw if w not in STOP or (w == "mean" and keep_mean)]
    expanded = []
    for w in toks:
        expanded.append(w)
        for x in synonyms.get(w, []):
            expanded.extend(tokenize(x))
    return _dedupe(stem(w) for w in expanded)


@dataclass
class Index:
    docs: list
    df: Dict[str, int]
    N: int
    avg: float


def build_index(sections) -> Index:
    docs = []
    for s in sections:
        strong = [stem(w) for w in tokenize(" ".join([s.title, " ".join(s.keywords), s.course]))]
        weak = [stem(w) for w in tokenize(" ".join([s.objective, s.body, s.example]))]
        tf: Dict[str, int] = {}
        for w in strong:
            tf[w] = tf.get(w, 0) + TUT["strong_field_weight"]
        for w in weak:
            if w not in STOP:
                tf[w] = tf.get(w, 0) + 1
        docs.append({"s": s, "tf": tf, "len": sum(tf.values()), "strong": set(strong)})
    df: Dict[str, int] = {}
    for d in docs:
        for w in d["tf"]:
            df[w] = df.get(w, 0) + 1
    return Index(docs=docs, df=df, N=len(docs), avg=sum(d["len"] for d in docs) / len(docs))


def search(index: Index, query: str, synonyms: Dict[str, List[str]], pref_level: Optional[int] = None) -> dict:
    """BM25 over every section at every level. Level is a tie-breaker, never a filter.

    Abstains (no source cited) unless the best score reaches tutor.min_score AND at least one
    query word matches the section's title, keywords or course.
    """
    q = normalise_query(query, synonyms)
    k1, b = TUT["bm25_k1"], TUT["bm25_b"]
    res = []
    for d in index.docs:
        score, matched = 0.0, []
        for w in q:
            f = d["tf"].get(w)
            if not f:
                continue
            idf = math.log(1 + (index.N - index.df[w] + 0.5) / (index.df[w] + 0.5))
            score += idf * (f * (k1 + 1)) / (f + k1 * (1 - b + b * d["len"] / index.avg))
            matched.append(w)
        strong_hits = sum(1 for w in matched if w in d["strong"])
        bonus = TUT["level_bonus"] if score > 0 and pref_level and d["s"].level == pref_level else 0
        if score > 0:
            res.append({"section": d["s"], "score": score + bonus, "raw": score,
                        "matched": matched, "strongHits": strong_hits})
    res.sort(key=lambda r: -r["score"])
    top = res[0] if res else None
    ok = bool(top) and top["raw"] >= TUT["min_score"] and top["strongHits"] >= 1
    conf = min(0.99, top["raw"] / (top["raw"] + 4)) if top else 0
    return {"query": q, "results": res[:3], "abstain": not ok, "confidence": conf}
