"""The service layer: one function per action a learner can take.

Every action that involves a decision becomes an Event handled by the orchestrator, so the
agents' decisions are always logged. Read-only views (path, analytics, logs) query the
database directly. The API (api.py) only translates HTTP requests into these calls.
"""
import json
from collections import Counter
from typing import Optional

from . import db
from . import engine as E
from . import queries as Q
from .agents import Event, Orchestrator
from .content import get_content

C = get_content()
SUS_QUESTIONS = [
    "I think that I would like to use this system frequently.", "I found the system unnecessarily complex.",
    "I thought the system was easy to use.",
    "I think that I would need the support of a technical person to be able to use this system.",
    "I found the various functions in this system were well integrated.",
    "I thought there was too much inconsistency in this system.",
    "I would imagine that most people would learn to use this system very quickly.",
    "I found the system very cumbersome to use.", "I felt very confident using the system.",
    "I needed to learn a lot of things before I could get going with this system."]


def study_forms() -> dict:
    """Parallel forms: form A = practice items of sections S01 and S03 of every competency; form B = their transfer items."""
    pre = [i.id for s in C.bank.SECTIONS if s.id.endswith(("S01", "S03")) for i in C.items_for(s.id, "practice")]
    post = [i.id for s in C.bank.SECTIONS if s.id.endswith(("S01", "S03")) for i in C.items_for(s.id, "transfer")]
    return {"pre": pre, "post": post, "ret": pre}


class Service:
    def __init__(self, con):
        self.con = con
        self.orc = Orchestrator(con, C)

    def _run(self, kind, learner, **data):
        ctx = self.orc.run(Event(kind, learner, data))
        return ctx, [d.agent for d in ctx.history]

    # ------------------------------------------------------------ learners
    def create_learner(self, name, course="Intro data science (Python)", target_level=2, minutes=20, demo=False):
        cur = self.con.execute("INSERT INTO learners (name, course, target_level, minutes, created, demo) "
                               "VALUES (?,?,?,?,?,?)", (name, course, target_level, minutes, db.today(), int(demo)))
        self.con.commit()
        return Q.get_learner(self.con, cur.lastrowid)

    def list_learners(self):
        return [dict(r) for r in self.con.execute("SELECT * FROM learners ORDER BY id")]

    # ------------------------------------------------------------ the core loop
    def submit_answer(self, learner, item_id, shown_answer, hint=False, ctx="train"):
        answer = Q.to_original_answer(item_id, shown_answer)
        c, chain = self._run("answer_submitted", learner, item=item_id, answer=answer, hint=hint, ctx=ctx)
        ev = c.decisions["evaluator"].data
        if ev.get("invalid"):
            return {"invalid": True, "message": "Please type a number."}
        out = {"ok": ev["ok"], "item": item_id, "agents": chain,
               "misconception": {"id": ev["mis"], "label": ev["mis_label"]} if ev.get("mis") else None,
               "correct_option": ev.get("correct_option"), "correct_answer": ev.get("correct_answer")}
        if not ev["ok"]:
            out["remediation"] = c.decisions["tutor"].data
        plan = c.decisions["planner"].data
        out["review"] = {"section": plan["section"], "due": plan["due"], "in_days": plan["due"] - db.today()}
        out["profile"] = c.decisions["profile"].data
        same = [i.id for i in C.items_for(C.items[item_id].section, "transfer") if i.id != item_id]
        out["transfer_item"] = (out["remediation"]["transfer_item"] if not ev["ok"] else (same[0] if same else None))
        return out

    # ------------------------------------------------------------ diagnostic
    def diagnostic_start(self, learner):
        self._run("diagnostic_started", learner)
        return self.diagnostic_get(learner)

    def diagnostic_get(self, learner) -> Optional[dict]:
        from .agents.diagnostic import load, summary
        r = self.con.execute("SELECT * FROM diagnostics WHERE learner = ?", (learner,)).fetchone()
        if not r:
            return None
        return {"done": bool(r["done"]), "competencies": summary(load(r["state"])),
                "current_item": Q.public_item(r["current_item"]) if r["current_item"] else None}

    def diagnostic_answer(self, learner, shown_answer):
        r = self.con.execute("SELECT * FROM diagnostics WHERE learner = ?", (learner,)).fetchone()
        if not r or r["done"]:
            raise ValueError("No diagnostic in progress")
        item_id = r["current_item"]
        c, chain = self._run("diagnostic_answer", learner, item=item_id, answer=Q.to_original_answer(item_id, shown_answer))
        if c.decisions["evaluator"].data.get("invalid"):
            return {"invalid": True, "message": "Please type a number."}
        return {**self.diagnostic_get(learner), "agents": chain}

    # ------------------------------------------------------------ tutor
    def ask_tutor(self, learner, question, pref_level=None):
        c, chain = self._run("question_asked", learner, question=question, pref_level=pref_level)
        return {**c.decisions["tutor"].data, "agents": chain}

    def ask_llm(self, log_id):
        row = self.con.execute("SELECT learner FROM tutor_log WHERE id = ?", (log_id,)).fetchone()
        if not row:
            raise KeyError("question not found")
        c, chain = self._run("llm_requested", row["learner"], log_id=log_id)
        t = c.decisions.get("tutor")
        if not t or t.data.get("error"):
            return {"error": t.data["error"] if t else c.history[-1].summary, "agents": chain}
        return {"answer": t.data["text"], "provider": t.data["provider"], "model": t.data["model"],
                **c.history[-1].data, "agents": chain}

    def tutor_preference(self, log_id, preference):
        self.con.execute("UPDATE tutor_log SET preference = ? WHERE id = ?", (preference, log_id))
        self.con.commit()

    # ------------------------------------------------------------ code explanation tasks
    def submit_explanation(self, learner, task_id, text):
        prev = self.con.execute("SELECT score FROM interpretations WHERE learner = ? AND task = ? ORDER BY id DESC LIMIT 1",
                                (learner, task_id)).fetchone()
        c, chain = self._run("interpretation_submitted", learner, task=task_id, text=text)
        return {**c.decisions["evaluator"].data, "linked_sections": c.decisions["tutor"].data["sections"],
                "previous": prev["score"] if prev else None, "agents": chain}

    def explanation_history(self, learner, task_id):
        return [dict(r) for r in self.con.execute(
            "SELECT id, day, score, text FROM interpretations WHERE learner = ? AND task = ? ORDER BY id", (learner, task_id))]

    # ------------------------------------------------------------ reviews, path, today
    def due_reviews(self, learner):
        return Q.due_reviews(self.con, learner)

    def upcoming_reviews(self, learner, limit=12):
        rows = self.con.execute("SELECT * FROM reviews WHERE learner = ? AND due > ? ORDER BY due LIMIT ?",
                                (learner, db.today(), limit))
        return [{**dict(r), "title": C.sections[r["section"]].title} for r in rows]

    def rate_review(self, learner, section, quality):
        if quality not in (1, 3, 4, 5):
            raise ValueError("quality must be 1, 3, 4 or 5")
        c, chain = self._run("review_rated", learner, section=section, quality=quality)
        return {**c.decisions["planner"].data, "agents": chain}

    def path(self, learner):
        return Q.section_states(self.con, learner)

    def today(self, learner):
        already = self.con.execute("SELECT 1 FROM events WHERE learner = ? AND kind = 'day_started' AND day = ?",
                                   (learner, db.today())).fetchone()
        if already:   # the day was already planned and logged: recompute quietly
            from .agents.base import Context
            ctx = Context(self.con, C, Event("day_started", learner))
            for name in ("profile", "planner", "motivational"):
                ctx.decisions[name] = self.orc.agents[name].handle(ctx.event, ctx)
            self.con.commit()
        else:
            ctx, _ = self._run("day_started", learner)
        d = db.today()
        answers_today = self.con.execute("SELECT COUNT(*) FROM evidence WHERE learner = ? AND day = ? AND ctx != 'eval'",
                                         (learner, d)).fetchone()[0]
        diag = self.con.execute("SELECT done FROM diagnostics WHERE learner = ?", (learner,)).fetchone()
        return {"plan": ctx.decisions["planner"].data["plan"], "nudge": ctx.decisions["motivational"].data.get("nudge"),
                "mastery": ctx.decisions["profile"].data["mastery"], "reviews_due": len(Q.due_reviews(self.con, learner)),
                "answers_today": answers_today, "diagnostic": None if not diag else ("done" if diag["done"] else "in_progress"),
                "day": d}

    def nudge_response(self, learner, nudge_id, response):
        self._run("nudge_response", learner, nudge=nudge_id, response=response)

    # ------------------------------------------------------------ peer help
    def create_group(self, name):
        cur = self.con.execute("INSERT INTO groups (name, created) VALUES (?,?)", (name, db.today()))
        self.con.commit()
        return {"id": cur.lastrowid, "name": name}

    def list_groups(self, learner=None):
        out = []
        for g in self.con.execute("SELECT * FROM groups ORDER BY id"):
            members = [dict(r) for r in self.con.execute(
                "SELECT l.id, l.name, m.consent FROM group_members m JOIN learners l ON l.id = m.learner WHERE m.grp = ?",
                (g["id"],))]
            out.append({**dict(g), "members": members, "member": any(m["id"] == learner for m in members)})
        return out

    def join_group(self, group, learner, consent):
        self.con.execute("INSERT OR REPLACE INTO group_members VALUES (?,?,?,?)", (group, learner, int(consent), db.today()))
        self.con.commit()

    def request_help(self, learner, comp, minutes=15, task=""):
        c, chain = self._run("help_requested", learner, comp=comp, minutes=minutes, task=task)
        return {**c.history[-1].data, "message": c.history[-1].summary, "agents": chain}

    def respond_help(self, learner, request_id, accept):
        c, chain = self._run("help_response", learner, request=request_id, accept=accept)
        return {**c.history[-1].data, "message": c.history[-1].summary, "agents": chain}

    def help_requests(self, learner):
        rows = self.con.execute(
            "SELECT h.*, r.name AS requester_name, p.name AS helper_name FROM help_requests h "
            "JOIN learners r ON r.id = h.requester JOIN learners p ON p.id = h.helper "
            "WHERE h.requester = ? OR h.helper = ? ORDER BY h.id DESC", (learner, learner))
        return [{**dict(r), "comp_name": C.bank.COMPS[r["comp"]].name,
                 "direction": "outgoing" if r["requester"] == learner else "incoming"} for r in rows]

    # ------------------------------------------------------------ study
    def consent(self, learner, agree=True, rng=None):
        c, chain = self._run("study_consent", learner, agree=agree, rng=rng)
        return {**c.history[-1].data, "agents": chain}

    def study_form(self, test):
        return [Q.public_item(i) for i in study_forms()[test]]

    def submit_study_test(self, learner, test, answers):
        ids = study_forms()[test]
        c, _ = self._run("study_test", learner, test=test, answers=list(zip(ids, answers)))
        return c.decisions["evaluator"].data

    def submit_sus(self, learner, answers, satisfaction):
        if len(answers) != 10 or not all(a in (1, 2, 3, 4, 5) for a in answers):
            raise ValueError("SUS needs 10 answers from 1 to 5")
        score = sum((a - 1) if i % 2 == 0 else (5 - a) for i, a in enumerate(answers)) * 2.5
        for test, val in (("sus", score), ("satisfaction", satisfaction)):
            self.con.execute("INSERT OR REPLACE INTO study_scores VALUES (?,?,?,?)", (learner, test, val, db.today()))
        self.con.commit()
        return {"sus": score, "satisfaction": satisfaction}

    def study_status(self, learner):
        L = Q.get_learner(self.con, learner)
        scores = {r["test"]: {"score": r["score"], "day": r["day"]}
                  for r in self.con.execute("SELECT * FROM study_scores WHERE learner = ?", (learner,))}
        return {"consented": bool(L["study_code"]), "code": L["study_code"], "arm": L["study_arm"], "scores": scores}

    def aggregated_export(self, learner):
        """Only aggregates: no answers, texts or individual errors leave the machine."""
        L = Q.get_learner(self.con, learner)
        ev = Q.evidence(self.con, learner)
        scores = {r["test"]: r["score"] for r in self.con.execute("SELECT * FROM study_scores WHERE learner = ?", (learner,))}
        prefs = Counter(p for (p,) in self.con.execute(
            "SELECT preference FROM tutor_log WHERE learner = ? AND preference IS NOT NULL", (learner,)))
        days = self.con.execute("SELECT COUNT(DISTINCT day) FROM evidence WHERE learner = ? AND ctx != 'eval'",
                                (learner,)).fetchone()[0]
        return {"code": L["study_code"], "arm": L["study_arm"], "pretest": scores.get("pre"),
                "posttest": scores.get("post"), "retention": scores.get("ret"), "sus": scores.get("sus"),
                "satisfaction": scores.get("satisfaction"), "active_days": days, "answers": len(ev),
                "accuracy": round(sum(e.ok for e in ev) / len(ev), 3) if ev else None,
                "transfer_successes": sum(e.ok and e.transfer for e in ev), "tutor_preferences": dict(prefs),
                "mastery": {k: (round(v, 3) if v is not None else None) for k, v in Q.mastery_by_comp(self.con, learner).items()}}

    # ------------------------------------------------------------ analytics and agents
    def analytics(self, learner):
        rows = self.con.execute("SELECT day, ok, misconception FROM evidence WHERE learner = ? AND ctx != 'eval' ORDER BY id",
                                (learner,)).fetchall()
        d = db.today()
        per_day = Counter(r["day"] for r in rows)
        rolling, seen = [], []
        for r in rows:
            seen.append(r["ok"])
            rolling.append((r["day"], sum(seen[-10:]) / len(seen[-10:])))
        last_per_day = {}
        for day, v in rolling:
            last_per_day[day] = v
        mis = Counter(r["misconception"] for r in rows if r["misconception"]).most_common(6)
        return {"answers": len(rows), "accuracy": (sum(r["ok"] for r in rows) / len(rows)) if rows else None,
                "active_days_28": sum(1 for x in range(d - 27, d + 1) if per_day.get(x)),
                "calendar": [{"day": x, "answers": per_day.get(x, 0)} for x in range(d - 27, d + 1)],
                "rolling_accuracy": [{"day": k, "accuracy": v} for k, v in sorted(last_per_day.items()) if k >= d - 27],
                "mastery": Q.mastery_by_comp(self.con, learner),
                "comp_answers": dict(Counter(r[0] for r in self.con.execute(
                    "SELECT comp FROM evidence WHERE learner = ? AND ctx != 'eval'", (learner,)))),
                "misconceptions": [{"id": k, "label": C.misconceptions[k].label, "section": C.misconceptions[k].section,
                                    "count": n} for k, n in mis],
                "explanations": self.con.execute("SELECT COUNT(*) FROM interpretations WHERE learner = ?",
                                                 (learner,)).fetchone()[0],
                "today": d}

    def agents_overview(self, learner=None):
        counts = Counter()
        q = "SELECT agent, COUNT(*) FROM agent_log" + (" WHERE learner = ?" if learner else "") + " GROUP BY agent"
        for a, n in self.con.execute(q, (learner,) if learner else ()):
            counts[a] = n
        return [{**a, "interventions": counts.get(a["name"], 0)} for a in self.orc.describe()]

    def events(self, learner, limit=30):
        evs = [dict(r) for r in self.con.execute("SELECT * FROM events WHERE learner = ? ORDER BY id DESC LIMIT ?",
                                                 (learner, limit))]
        for e in evs:
            e["steps"] = [{"agent": r["agent"], "summary": r["summary"]} for r in self.con.execute(
                "SELECT agent, summary FROM agent_log WHERE event = ? ORDER BY step", (e["id"],))]
        return evs
