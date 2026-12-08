"""Motivational agent: offers nudges and records responses. It never changes a score."""
from .. import db
from .. import queries as Q
from .base import Agent, Decision


class MotivationalAgent(Agent):
    name = "motivational"
    title = "Motivational"
    role = "Offers one nudge a day when the learner has not practised, and records the response separately from scores."
    implementation = "simple adaptive policy"
    tags = ["nudges", "daily goal", "never changes scores"]

    def on_day_started(self, event, ctx):
        con, lid, d = ctx.con, event.learner, db.today()
        practised = con.execute("SELECT 1 FROM evidence WHERE learner = ? AND day = ? LIMIT 1", (lid, d)).fetchone()
        existing = con.execute("SELECT * FROM nudges WHERE learner = ? AND day = ?", (lid, d)).fetchone()
        if existing:
            return Decision(self.name, "nudge already offered today",
                            {"nudge": dict(existing) if existing["response"] is None else None})
        if practised:
            return Decision(self.name, "learner already active today: no nudge", {"nudge": None})
        due = len(Q.due_reviews(con, lid))
        weakest = ctx.get("profile", "weakest")
        if due:
            msg = f"You have {due} review(s) due. Five minutes today keeps them on schedule."
        elif weakest:
            msg = f"A 10-minute session on {ctx.content.bank.COMPS[weakest].name} would strengthen your weakest area."
        else:
            msg = "Start with the diagnostic: about 15 questions to place you in each competency."
        cur = con.execute("INSERT INTO nudges (learner, day, message) VALUES (?,?,?)", (lid, d, msg))
        return Decision(self.name, "nudge offered", {"nudge": {"id": cur.lastrowid, "message": msg}})

    def on_nudge_response(self, event, ctx):
        ctx.con.execute("UPDATE nudges SET response = ? WHERE id = ? AND learner = ?",
                        (event.data["response"], event.data["nudge"], event.learner))
        return Decision(self.name, f"nudge {event.data['response']} (logged separately; scores unchanged)",
                        {"response": event.data["response"]})
