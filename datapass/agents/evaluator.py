"""Evaluator agent: grades answers and written explanations, and stores the evidence first."""
import json

from .. import db
from .. import engine as E
from .. import queries as Q
from .base import Agent, Decision


class EvaluatorAgent(Agent):
    name = "evaluator"
    title = "Evaluator"
    role = ("Grades answers, links each wrong option or common wrong value to a misconception, "
            "and scores code explanations with a visible rubric.")
    implementation = "deterministic rules + rubric"
    tags = ["grading", "misconceptions", "rubric", "evidence first"]

    def _grade_and_store(self, event, ctx, kind):
        c, it = ctx.content, ctx.content.items[event.data["item"]]
        g = E.grade_item(it, event.data["answer"])
        if g.get("invalid"):
            return Decision(self.name, "answer is not a number; nothing stored", {"invalid": True}, stop=True)
        cur = ctx.con.execute(
            "INSERT INTO evidence (learner, day, item, section, comp, answer, ok, hint, transfer, misconception, ctx) "
            "VALUES (?,?,?,?,?,?,?,?,?,?,?)",
            (event.learner, db.today(), it.id, it.section, c.comp_of(it.id), str(event.data["answer"]), int(g["ok"]),
             int(bool(event.data.get("hint"))), int(it.role == "transfer"), g["mis"], kind))
        data = {"ok": g["ok"], "mis": g["mis"], "item": it.id, "section": it.section, "evidence_id": cur.lastrowid}
        if g["mis"]:
            data["mis_label"] = c.misconceptions[g["mis"]].label
        if not g["ok"]:
            if it.type == "mcq":
                data["correct_option"] = Q.to_display_index(it.id, next(i for i, o in enumerate(it.options) if o.ok))
            else:
                data["correct_answer"] = it.answer
        summary = f"{it.id} {'correct' if g['ok'] else 'wrong'}" + (f" -> {g['mis']}" if g["mis"] else "")
        return Decision(self.name, summary, data)

    def on_answer_submitted(self, event, ctx):
        return self._grade_and_store(event, ctx, event.data.get("ctx", "train"))

    def on_diagnostic_answer(self, event, ctx):
        return self._grade_and_store(event, ctx, "diag")

    def on_interpretation_submitted(self, event, ctx):
        t = ctx.content.tasks[event.data["task"]]
        g = E.grade_interpretation(t, event.data["text"])
        ctx.con.execute("INSERT INTO interpretations (learner, day, task, text, score, details) VALUES (?,?,?,?,?,?)",
                        (event.learner, db.today(), t.id, event.data["text"], g["score"], json.dumps(g)))
        return Decision(self.name, f"{t.id} scored {g['score']}/100"
                        + (f"; flagged {', '.join(g['misFound'])}" if g["misFound"] else ""), g)

    def on_study_test(self, event, ctx):
        """Pre-, post- or retention test: only the score is stored, never the answers."""
        score = 0
        for item_id, shown in event.data["answers"]:
            score += int(E.grade_item(ctx.content.items[item_id], Q.to_original_answer(item_id, shown))["ok"])
        ctx.con.execute("INSERT OR REPLACE INTO study_scores VALUES (?,?,?,?)",
                        (event.learner, event.data["test"], score, db.today()))
        return Decision(self.name, f"{event.data['test']} test: {score}/{len(event.data['answers'])}",
                        {"score": score, "n": len(event.data["answers"])})
