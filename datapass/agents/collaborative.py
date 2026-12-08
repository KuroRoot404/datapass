"""Collaborative agent: matches a learner who asks for help with a consenting group member."""
from .. import db
from .. import engine as E
from .. import queries as Q
from ..config import CONFIG
from .base import Agent, Decision

SHARED_FIELDS = ("competency", "minutes", "task")   # all that is ever shared with a helper


class CollaborativeAgent(Agent):
    name = "collaborative"
    title = "Collaborative"
    role = ("Matches a learner asking for help with a group member who is strong in that competency. "
            "Nothing is shared until the helper accepts, and then only the competency, duration and task.")
    implementation = "competency matching"
    tags = ["peer help", "consent", "minimal sharing"]

    def on_help_requested(self, event, ctx):
        con, lid, comp = ctx.con, event.learner, event.data["comp"]
        cfg = CONFIG["collaboration"]
        candidates = con.execute(
            "SELECT DISTINCT m2.learner FROM group_members m1 JOIN group_members m2 ON m1.grp = m2.grp "
            "WHERE m1.learner = ? AND m2.learner != ? AND m2.consent = 1", (lid, lid)).fetchall()
        busy = {r[0] for r in con.execute("SELECT helper FROM help_requests WHERE status = 'pending'")}
        best, best_m = None, -1.0
        for (cand,) in candidates:
            ev = Q.evidence(con, cand, comp=comp)
            m = E.mastery(ev)
            if cand in busy or m is None or len(ev) < cfg["helper_min_answers"] or m < cfg["helper_min_mastery"]:
                continue
            if m > best_m:
                best, best_m = cand, m
        if best is None:
            cname = ctx.content.bank.COMPS[comp].name
            return Decision(self.name, f"no helper available yet for {cname}", {"status": "no_helper"})
        cur = con.execute("INSERT INTO help_requests (requester, helper, comp, minutes, task, status, created) "
                          "VALUES (?,?,?,?,?, 'pending', ?)",
                          (lid, best, comp, event.data.get("minutes", 15), event.data.get("task", ""), db.today()))
        name, cname = Q.get_learner(con, best)["name"], ctx.content.bank.COMPS[comp].name
        return Decision(self.name, f"proposed {name} for {cname}; waiting for their answer",
                        {"status": "pending", "request": cur.lastrowid, "helper": name, "shared": list(SHARED_FIELDS)})

    def on_help_response(self, event, ctx):
        status = "accepted" if event.data["accept"] else "declined"
        ctx.con.execute("UPDATE help_requests SET status = ?, responded = ? WHERE id = ?",
                        (status, db.today(), event.data["request"]))
        return Decision(self.name, f"request {event.data['request']} {status}", {"status": status})
