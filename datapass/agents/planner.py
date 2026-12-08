"""Planner agent: schedules reviews (SM-2) and builds the daily session."""
from .. import db
from .. import engine as E
from .. import queries as Q
from .base import Agent, Decision


class PlannerAgent(Agent):
    name = "planner"
    title = "Planner"
    role = "Schedules each section's next review with SM-2 and builds the daily session from the learner's evidence."
    implementation = "rules + SM-2"
    tags = ["SM-2", "daily session", "priorities"]

    def _schedule(self, ctx, learner, section, quality):
        r = E.sm2(Q.get_review(ctx.con, learner, section), quality, db.today())
        Q.put_review(ctx.con, learner, section, r)
        return r

    def on_answer_submitted(self, event, ctx):
        d = db.today()
        if ctx.get("evaluator", "ok"):
            section = ctx.get("evaluator", "section")
            rv = Q.get_review(ctx.con, event.learner, section)
            if rv is None or rv.due <= d:
                rv = self._schedule(ctx, event.learner, section, 4)
            return Decision(self.name, f"{section}: next review in {rv.due - d} day(s)",
                            {"section": section, "due": rv.due, "interval": rv.interval})
        target = ctx.get("tutor", "target")
        rv = self._schedule(ctx, event.learner, target, 1)
        return Decision(self.name, f"{target}: review tomorrow (SM-2 reset)",
                        {"section": target, "due": rv.due, "interval": rv.interval})

    def on_interpretation_submitted(self, event, ctx):
        mis = ctx.decisions["evaluator"].data["misFound"]
        due = {}
        for m in mis:
            s = ctx.content.misconceptions[m].section
            due[s] = self._schedule(ctx, event.learner, s, 1).due
        return Decision(self.name, f"scheduled {len(due)} review(s)" if due else "no review needed", {"scheduled": due})

    def on_review_rated(self, event, ctx):
        r = self._schedule(ctx, event.learner, event.data["section"], event.data["quality"])
        return Decision(self.name, f"{event.data['section']} rated {event.data['quality']}: next in {r.interval} day(s)",
                        {"section": event.data["section"], "ef": r.ef, "interval": r.interval, "reps": r.reps, "due": r.due})

    def on_day_started(self, event, ctx):
        con, lid = ctx.con, event.learner
        learner = Q.get_learner(con, lid)
        if learner and learner["study_arm"] == "fixed":
            nxt = next((p for p in Q.section_states(con, lid) if p["key"] != "ready"), None)
            plan = [{"minutes": learner["minutes"], "kind": "fixed", "section": nxt["section"], "title": nxt["title"],
                     "why": "Fixed path (study control group)"}] if nxt else []
            return Decision(self.name, "fixed path: next section in course order", {"plan": plan})
        plan, states, due = [], Q.section_states(con, lid), Q.due_reviews(con, lid)
        if due:
            plan.append({"minutes": min(8, 2 + 2 * len(due)), "kind": "reviews", "count": len(due),
                         "title": f"{len(due)} review(s) due", "why": "SM-2 schedule"})
        weak = sorted([p for p in states if p["key"] in ("consolidate", "training")], key=lambda p: p["m"])
        if weak:
            w = weak[0]
            plan.append({"minutes": 8, "kind": "remediate", "section": w["section"], "title": w["title"],
                         "why": f"{w['label']} · {round(w['m'] * 100)}%"})
        almost = next((p for p in states if p["key"] == "almost" and not p["checks"]["transfer"]), None)
        if almost:
            plan.append({"minutes": 5, "kind": "transfer", "section": almost["section"], "title": almost["title"],
                         "why": "Almost ready: transfer missing"})
        if len(plan) < 3:
            new = next((p for p in states if p["key"] == "discovery"), None)
            if new:
                plan.append({"minutes": 6, "kind": "discover", "section": new["section"], "title": new["title"],
                             "why": f"New: L{new['level']}"})
        return Decision(self.name, f"{len(plan)} activity(ies) planned", {"plan": plan})
