"""Ethics agent: consent, data minimisation, and guardrails around the optional LLM."""
import json

from .. import llm
from .base import Agent, Decision


class EthicsAgent(Agent):
    name = "ethics"
    title = "Ethics"
    role = ("Checks consent, keeps data local, removes personal details from LLM requests and flags "
            "any LLM citation outside the retrieved sections.")
    implementation = "guardrails"
    tags = ["consent", "privacy", "citations", "aggregates only"]

    def on_answer_submitted(self, event, ctx):
        return Decision(self.name, "evidence kept locally; nothing shared", {"shared": []})

    def on_interpretation_submitted(self, event, ctx):
        return Decision(self.name, "text kept locally; nothing shared", {"shared": []})

    def on_question_asked(self, event, ctx):
        return Decision(self.name, "logged question and retrieved section ids only", {"shared": []})

    def on_llm_requested(self, event, ctx):
        row = ctx.con.execute("SELECT * FROM tutor_log WHERE id = ?", (event.data["log_id"],)).fetchone()
        if row is None:
            return Decision(self.name, "unknown question", {"error": "unknown question"}, stop=True)
        retrieved = [] if row["abstain"] else [r["section"] for r in json.loads(row["retrieved"])]
        if "tutor" not in ctx.decisions:
            # phase 1: prepare a minimal prompt (question + public course text only)
            question = llm.sanitize(row["question"])
            sections = [ctx.content.sections[s] for s in retrieved]
            prompt = llm.build_prompt(question, sections)
            return Decision(self.name, f"prompt prepared: question + {len(sections)} section(s); no learner data",
                            {"prompt": prompt, "sections": sections, "retrieved": retrieved,
                             "redacted": question != row["question"]})
        # phase 2: check what came back
        t = ctx.decisions["tutor"].data
        check = llm.validate_citations(t["text"], retrieved)
        ctx.con.execute("UPDATE tutor_log SET llm_provider = ?, llm_model = ?, llm_prompt_hash = ?, llm_answer = ?, "
                        "llm_cited = ?, llm_outside = ? WHERE id = ?",
                        (t["provider"], t["model"], t["prompt_hash"], t["text"], json.dumps(check["cited"]),
                         json.dumps(check["outside"]), event.data["log_id"]))
        flag = f"; flagged {', '.join(check['outside'])}" if check["outside"] else ""
        return Decision(self.name, f"citations checked: {len(check['cited'])} cited{flag}", check)

    def on_help_requested(self, event, ctx):
        ok = ctx.con.execute("SELECT 1 FROM group_members WHERE learner = ? AND consent = 1",
                             (event.learner,)).fetchone()
        if not ok:
            return Decision(self.name, "blocked: join a group and consent to peer help first",
                            {"allowed": False}, stop=True)
        return Decision(self.name, "consent checked; only competency, duration and task will be shared",
                        {"allowed": True})

    def on_help_response(self, event, ctx):
        r = ctx.con.execute("SELECT * FROM help_requests WHERE id = ?", (event.data["request"],)).fetchone()
        if not r or r["helper"] != event.learner or r["status"] != "pending":
            return Decision(self.name, "blocked: only the proposed helper can answer a pending request",
                            {"allowed": False}, stop=True)
        return Decision(self.name, "helper confirmed", {"allowed": True})

    def on_study_consent(self, event, ctx):
        if not event.data.get("agree"):
            return Decision(self.name, "blocked: consent not given", {"allowed": False}, stop=True)
        return Decision(self.name, "consent recorded", {"allowed": True})

    def on_study_test(self, event, ctx):
        return Decision(self.name, "score stored; answers discarded", {"shared": []})
