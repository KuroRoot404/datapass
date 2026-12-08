"""Orchestrator: decides which agents act on an event, in which order, and logs every decision.

ROUTES maps an event kind to a function that returns the chain of agent names, given the
decisions taken so far. Most chains are fixed; an answer's chain depends on whether the
Evaluator found it correct.

Each agent's writes are committed as soon as it has finished, so the evidence written by the
Evaluator is kept even if a later agent fails (the "evidence first" rule).
"""
import json
from typing import Callable, Dict, List

from .. import db
from ..content import get_content
from .base import Context, Decision, Event
from .collaborative import CollaborativeAgent
from .diagnostic import DiagnosticAgent
from .ethics import EthicsAgent
from .evaluator import EvaluatorAgent
from .motivational import MotivationalAgent
from .planner import PlannerAgent
from .profile import ProfileAgent
from .tutor import TutorAgent


def _answer_route(ctx: Context) -> List[str]:
    if "evaluator" not in ctx.decisions:
        return ["evaluator"]
    if ctx.get("evaluator", "ok"):
        return ["evaluator", "profile", "planner"]
    return ["evaluator", "tutor", "planner", "profile", "ethics"]


ROUTES: Dict[str, Callable[[Context], List[str]]] = {
    "answer_submitted": _answer_route,
    "diagnostic_started": lambda c: ["diagnostic"],
    "diagnostic_answer": lambda c: ["evaluator", "diagnostic", "profile"],
    "interpretation_submitted": lambda c: ["evaluator", "tutor", "planner", "ethics"],
    "question_asked": lambda c: ["tutor", "ethics"],
    "llm_requested": lambda c: ["ethics", "tutor", "ethics"],
    "review_rated": lambda c: ["planner", "profile"],
    "day_started": lambda c: ["profile", "planner", "motivational"],
    "nudge_response": lambda c: ["motivational"],
    "help_requested": lambda c: ["ethics", "collaborative"],
    "help_response": lambda c: ["ethics", "collaborative"],
    "study_consent": lambda c: ["ethics", "profile"],
    "study_test": lambda c: ["evaluator", "ethics"],
}

TRIGGERS = {
    "answer_submitted": lambda e: f"answer {e.data.get('item')}",
    "diagnostic_answer": lambda e: f"diagnostic answer {e.data.get('item')}",
    "interpretation_submitted": lambda e: f"explanation {e.data.get('task')}",
    "review_rated": lambda e: f"review {e.data.get('section')} rated {e.data.get('quality')}",
}


class Orchestrator:
    def __init__(self, con, content=None):
        self.con = con
        self.content = content or get_content()
        agents = [ProfileAgent(), DiagnosticAgent(self.content), TutorAgent(self.content), EvaluatorAgent(),
                  PlannerAgent(), MotivationalAgent(), CollaborativeAgent(), EthicsAgent()]
        self.agents = {a.name: a for a in agents}

    def describe(self) -> list:
        return [a.describe() for a in self.agents.values()]

    def run(self, event: Event) -> Context:
        if event.kind not in ROUTES:
            raise ValueError(f"unknown event kind {event.kind}")
        ctx = Context(self.con, self.content, event)
        trigger = TRIGGERS.get(event.kind, lambda e: e.kind.replace("_", " "))(event)
        cur = self.con.execute("INSERT INTO events (learner, day, kind, trigger, chain, summary) VALUES (?,?,?,?,?,?)",
                               (event.learner, db.today(), event.kind, trigger, "", ""))
        event_id = cur.lastrowid
        self.con.commit()
        step = 0
        try:
            while True:
                chain = ROUTES[event.kind](ctx)
                if step >= len(chain):
                    break
                agent = self.agents[chain[step]]
                decision: Decision = agent.handle(event, ctx)
                ctx.decisions[agent.name] = decision
                ctx.history.append(decision)
                self.con.execute("INSERT INTO agent_log (event, learner, step, agent, summary, decision) "
                                 "VALUES (?,?,?,?,?,?)", (event_id, event.learner, step, agent.name, decision.summary,
                                                          json.dumps(_jsonable(decision.data))))
                self.con.commit()          # this agent's work is kept even if a later one fails
                step += 1
                if decision.stop:
                    break
        except Exception:
            self.con.rollback()
            self._close(event_id, ctx, failed=True)
            raise
        self._close(event_id, ctx)
        return ctx

    def _close(self, event_id, ctx, failed=False):
        chain = " -> ".join(d.agent for d in ctx.history)
        summary = "; ".join(d.summary for d in ctx.history[-2:]) + (" (failed)" if failed else "")
        self.con.execute("UPDATE events SET chain = ?, summary = ? WHERE id = ?", (chain, summary, event_id))
        self.con.commit()


def _jsonable(x):
    """Decisions may hold content objects (sections); keep only what can be logged as JSON."""
    if isinstance(x, dict):
        return {k: _jsonable(v) for k, v in x.items() if k not in ("prompt", "sections", "rng")}
    if isinstance(x, (list, tuple)):
        return [_jsonable(v) for v in x]
    if isinstance(x, (str, int, float, bool)) or x is None:
        return x
    return str(x)
