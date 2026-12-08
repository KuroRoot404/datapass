"""Diagnostic agent: adaptive placement test (1PL model, largest-uncertainty competency first)."""
import json

from .. import engine as E
from .. import queries as Q
from .base import Agent, Decision


def dump(state) -> str:
    return json.dumps({k: vars(v) for k, v in state.items()})


def load(s: str):
    return {k: E.CompState(**v) for k, v in json.loads(s).items()}


def summary(state) -> dict:
    return {c: {"theta": s.theta, "se": None if E.se(s) == float("inf") else E.se(s), "n": s.n,
                "done": s.done, "level": E.level_of(s.theta)} for c, s in state.items()}


class DiagnosticAgent(Agent):
    name = "diagnostic"
    title = "Diagnostic"
    role = ("Chooses the next diagnostic question, estimates ability and its uncertainty per competency, "
            "and stops each competency once it is confident enough.")
    implementation = "1PL item response model"
    tags = ["adaptive", "standard error stop", "L1-L4"]

    def __init__(self, content):
        self.items = [E.DiagItem(i.id, content.comp_of(i.id), i.section, i.role, content.level_of(i.id))
                      for i in content.bank.ITEMS]

    def _next(self, ctx, state):
        return E.next_diag_item(state, self.items, lambda it: Q.difficulty(ctx.con, it.id))

    def on_diagnostic_started(self, event, ctx):
        state = E.new_diag(ctx.content.comps)
        comp, it = self._next(ctx, state)
        ctx.con.execute("INSERT OR REPLACE INTO diagnostics VALUES (?,?,?,0)", (event.learner, dump(state), it.id))
        return Decision(self.name, f"started; first item {it.id} ({comp}, largest uncertainty)",
                        {"next_item": it.id, "done": False, "competencies": summary(state)})

    def on_diagnostic_answer(self, event, ctx):
        r = ctx.con.execute("SELECT * FROM diagnostics WHERE learner = ?", (event.learner,)).fetchone()
        item_id = event.data["item"]
        state = load(r["state"])
        comp = ctx.content.comp_of(item_id)
        state = E.update_diag(state, comp, Q.difficulty(ctx.con, item_id), int(ctx.get("evaluator", "ok")),
                              ctx.content.items[item_id].section)
        step = self._next(ctx, state)
        ctx.con.execute("UPDATE diagnostics SET state = ?, current_item = ?, done = ? WHERE learner = ?",
                        (dump(state), step[1].id if step else None, int(step is None), event.learner))
        c = state[comp]
        return Decision(self.name, f"{comp}: theta {c.theta:.2f}" + (f", SE {E.se(c):.2f}" if c.info else "")
                        + ("; diagnostic finished" if step is None else f"; next {step[1].id}"),
                        {"next_item": step[1].id if step else None, "done": step is None, "competencies": summary(state)})
