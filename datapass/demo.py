"""Demo data: three synthetic learners with a deterministic history.

Every action goes through the real service and agents (with the clock moved back day by day),
so the demo's logs, reviews and mastery are exactly what the system would produce.
All demo learners are labelled "(demo)" and flagged demo = 1 in the database.
"""
import random

from . import db
from .content import get_content
from .queries import option_order
from .service import Service

C = get_content()
SEED = 7
HISTORY_DAYS = 21

MAYA_SKILL = {"PY": 0.85, "WRG": 0.72, "VIZ": 0.78, "MLW": 0.45, "EVL": 0.40}
LEO_SKILL = {"PY": 0.9, "WRG": 0.92, "VIZ": 0.8, "MLW": 0.88, "EVL": 0.93}


def _answer_for(item, correct, rng):
    """The displayed answer a learner would give: the key, or a wrong option / common wrong value."""
    if item.type == "mcq":
        order = option_order(item.id)
        idx = next(i for i, o in enumerate(item.options) if o.ok) if correct else \
            rng.choice([i for i, o in enumerate(item.options) if not o.ok])
        return order.index(idx)
    if correct:
        return str(item.answer)
    return str(rng.choice(item.wrong).v) if item.wrong else str(item.answer + 1)


def _practise(svc, learner, skill, rng, n, day_progress):
    items = C.bank.ITEMS
    for _ in range(n):
        it = rng.choice(items)
        comp = C.comp_of(it.id)
        p = min(0.95, skill[comp] + 0.12 * day_progress - 0.06 * (C.level_of(it.id) - 2))
        hint = it.role == "practice" and rng.random() < 0.15
        svc.submit_answer(learner, it.id, _answer_for(it, rng.random() < p, rng), hint=hint)


def seed_demo(con) -> dict:
    rng = random.Random(SEED)
    db.clear_learner_data(con)
    svc = Service(con)
    real_today = db.today
    start = real_today() - HISTORY_DAYS
    try:
        day = {"n": start}
        db.today = lambda: day["n"]
        maya = svc.create_learner("Maya (demo)", "Intro data science (Python)", 2, 20, demo=True)["id"]
        leo = svc.create_learner("Leo (demo)", "Intro data science (Python)", 3, 30, demo=True)["id"]
        svc.create_learner("Sam (demo, new learner)", "Intro data science (Python)", 2, 15, demo=True)
        grp = svc.create_group("Demo study group")["id"]
        svc.join_group(grp, maya, True)
        svc.join_group(grp, leo, True)

        # Maya's diagnostic on day 1
        d = svc.diagnostic_start(maya)
        while not d["done"]:
            it = C.items[d["current_item"]["id"]]
            d = svc.diagnostic_answer(maya, _answer_for(it, rng.random() < MAYA_SKILL[C.comp_of(it.id)], rng))

        for offset in range(HISTORY_DAYS):
            day["n"] = start + offset
            progress = offset / HISTORY_DAYS
            for learner, skill in ((maya, MAYA_SKILL), (leo, LEO_SKILL)):
                for r in svc.due_reviews(learner):
                    if rng.random() < 0.7:
                        svc.rate_review(learner, r["section"], rng.choice([3, 4, 4, 5]))
                if rng.random() < (0.65 if learner == maya else 0.5):
                    _practise(svc, learner, skill, rng, rng.randint(3, 6), progress)
            if offset == HISTORY_DAYS - 7:
                svc.submit_explanation(maya, "T3", "The model has 96% accuracy which is very good, so the risk team can use it.")
                svc.ask_tutor(maya, "why does my merge return more rows than my table", 2)
            if offset == HISTORY_DAYS - 3:
                svc.submit_explanation(maya, "T3", "Fraud is rare (2%), so always predicting no fraud already gives 98% "
                                       "accuracy and 0.96 is misleading. Recall of 0.30 means the model misses 70% of fraud, "
                                       "and precision of 0.50 means half of the alerts are false alarms.")
                svc.ask_tutor(maya, "difference between precision and recall", 3)

        # the day before today: two mistakes, so reviews are due today
        day["n"] = real_today() - 1
        for iid in ("EVL-03", "MLW-03"):
            it = C.items[iid]
            svc.submit_answer(maya, iid, _answer_for(it, False, rng))
    finally:
        db.today = real_today
    counts = {t: con.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]
              for t in ("learners", "evidence", "reviews", "events", "agent_log", "interpretations", "tutor_log")}
    return {"seeded": True, "counts": counts}
