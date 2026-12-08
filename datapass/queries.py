"""Small read/write helpers shared by the agents and the service layer."""
import hashlib
from typing import List, Optional

from . import db
from . import engine as E
from .content import get_content

C = get_content()


def option_order(item_id: str) -> List[int]:
    """A fixed shuffled order of an item's options, seeded by its id (so the key is not always first)."""
    n = len(C.items[item_id].options or [])
    return sorted(range(n), key=lambda i: hashlib.sha256(f"{item_id}:{i}".encode()).hexdigest())


def public_item(item_id: str) -> dict:
    """An item as the learner sees it: options shuffled, no answer key, no misconception tags."""
    it = C.items[item_id]
    out = {"id": it.id, "section": it.section, "comp": C.comp_of(it.id), "level": C.level_of(it.id),
           "role": it.role, "type": it.type, "stem": it.stem, "code": it.code,
           "section_title": C.sections[it.section].title}
    if it.type == "mcq":
        out["options"] = [it.options[i].t for i in option_order(it.id)]
    if it.role == "practice":
        out["has_hint"] = bool(it.hint)
    return out


def to_original_answer(item_id: str, answer):
    """Map the index the learner clicked (shuffled order) back to the bank's option index."""
    it = C.items[item_id]
    if it.type != "mcq":
        return answer
    try:
        return option_order(item_id)[int(answer)]
    except (ValueError, IndexError, TypeError):
        return -1


def to_display_index(item_id: str, original: int) -> int:
    return option_order(item_id).index(original)


def evidence(con, learner: int, section: Optional[str] = None, comp: Optional[str] = None) -> List[E.Evidence]:
    """Learning evidence (evaluation tests excluded), oldest first."""
    q, args = "SELECT * FROM evidence WHERE learner = ? AND ctx != 'eval'", [learner]
    if section:
        q += " AND section = ?"
        args.append(section)
    if comp:
        q += " AND comp = ?"
        args.append(comp)
    rows = con.execute(q + " ORDER BY id", args).fetchall()
    return [E.Evidence(r["item"], bool(r["ok"]), bool(r["hint"]), bool(r["transfer"])) for r in rows]


def difficulty(con, item_id: str) -> float:
    n, err = con.execute("SELECT COUNT(*), COALESCE(SUM(1 - ok), 0) FROM evidence WHERE item = ? AND ctx != 'eval'",
                         (item_id,)).fetchone()
    return E.item_difficulty(C.level_of(item_id), n, err)


def get_review(con, learner, section) -> Optional[E.Review]:
    r = con.execute("SELECT * FROM reviews WHERE learner = ? AND section = ?", (learner, section)).fetchone()
    return E.Review(r["ef"], r["interval"], r["reps"], r["due"]) if r else None


def put_review(con, learner, section, r: E.Review):
    con.execute("INSERT OR REPLACE INTO reviews VALUES (?,?,?,?,?,?)",
                (learner, section, r.ef, r.interval, r.reps, r.due))


def get_learner(con, learner: int) -> Optional[dict]:
    r = con.execute("SELECT * FROM learners WHERE id = ?", (learner,)).fetchone()
    return dict(r) if r else None


def section_states(con, learner: int) -> list:
    out = []
    for s in C.bank.SECTIONS:
        st = E.section_state(evidence(con, learner, section=s.id))
        rv = get_review(con, learner, s.id)
        out.append({"section": s.id, "title": s.title, "comp": s.comp, "level": s.level, **st,
                    "review_due": rv.due if rv else None})
    return out


def mastery_by_comp(con, learner: int) -> dict:
    return {c: E.mastery(evidence(con, learner, comp=c)) for c in C.comps}


def due_reviews(con, learner: int) -> list:
    rows = con.execute("SELECT * FROM reviews WHERE learner = ? AND due <= ? ORDER BY due", (learner, db.today()))
    return [{**dict(r), "title": C.sections[r["section"]].title} for r in rows]
