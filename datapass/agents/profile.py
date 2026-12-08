"""Profile agent: keeps the learner model (mastery per competency and per section, Ready checks)."""
import random

from .. import db
from .. import engine as E
from .. import queries as Q
from .base import Agent, Decision


class ProfileAgent(Agent):
    name = "profile"
    title = "Profile"
    role = ("Keeps the learner model: course, target level, mastery per competency and per section, "
            "and the four Ready checks.")
    implementation = "rules over the learner's history"
    tags = ["mastery", "Ready checks", "learner model"]

    def _section_update(self, event, ctx, section):
        st = E.section_state(Q.evidence(ctx.con, event.learner, section=section))
        comp = ctx.content.sections[section].comp
        m = E.mastery(Q.evidence(ctx.con, event.learner, comp=comp))
        return Decision(self.name, f"{section}: {st['label']}" + (f" ({st['m']:.0%})" if "m" in st else ""),
                        {"section": section, "state": st, "comp": comp, "comp_mastery": m})

    def on_answer_submitted(self, event, ctx):
        return self._section_update(event, ctx, ctx.get("evaluator", "section"))

    def on_diagnostic_answer(self, event, ctx):
        return self._section_update(event, ctx, ctx.get("evaluator", "section"))

    def on_review_rated(self, event, ctx):
        return self._section_update(event, ctx, event.data["section"])

    def on_day_started(self, event, ctx):
        m = Q.mastery_by_comp(ctx.con, event.learner)
        known = {k: v for k, v in m.items() if v is not None}
        weakest = min(known, key=known.get) if known else None
        return Decision(self.name, f"weakest competency: {weakest}" if weakest else "no evidence yet",
                        {"mastery": m, "weakest": weakest})

    def on_study_consent(self, event, ctx):
        """Random assignment to the adaptive or fixed arm (true randomisation, not alternation)."""
        rng = event.data.get("rng") or random.SystemRandom()
        code = "DP-" + "".join(rng.choice("ABCDEFGHJKLMNPQRSTUVWXYZ23456789") for _ in range(5))
        arm = rng.choice(["adaptive", "fixed"])
        ctx.con.execute("UPDATE learners SET study_code = ?, study_arm = ?, consent_day = ? WHERE id = ?",
                        (code, arm, db.today(), event.learner))
        return Decision(self.name, f"study code {code}, arm {arm}", {"code": code, "arm": arm})
