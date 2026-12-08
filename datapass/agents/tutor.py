"""Tutor agent: finds the exact course section for a mistake or a question, at any level."""
import json

from .. import engine as E
from .. import llm
from .base import Agent, Decision


class TutorAgent(Agent):
    name = "tutor"
    title = "Tutor"
    role = ("Finds the exact section that repairs a misconception or answers a question, across all levels, "
            "offers a transfer question, and says so when nothing in the library fits.")
    implementation = "BM25 retrieval + optional grounded LLM"
    tags = ["retrieval", "sources", "transfer", "abstention"]

    def __init__(self, content):
        self.index = E.build_index(content.bank.SECTIONS)

    def on_answer_submitted(self, event, ctx):
        c = ctx.content
        mis, item = ctx.get("evaluator", "mis"), ctx.get("evaluator", "item")
        target = c.misconceptions[mis].section if mis else c.items[item].section
        s = c.sections[target]
        transfer = [i.id for i in c.items_for(target, "transfer") if i.id != item]
        return Decision(self.name, f"remediation -> {target} ({s.title})",
                        {"target": target, "title": s.title, "level": s.level, "objective": s.objective,
                         "example": s.example, "transfer_item": transfer[0] if transfer else None})

    def on_interpretation_submitted(self, event, ctx):
        g = ctx.decisions["evaluator"].data
        sections = [e["section"] for e in g["elements"] if not e["hit"]]
        sections += [ctx.content.misconceptions[m].section for m in g["misFound"]]
        sections = list(dict.fromkeys(sections))
        return Decision(self.name, f"linked {len(sections)} section(s)" if sections else "nothing to remediate",
                        {"sections": sections})

    def on_question_asked(self, event, ctx):
        q, pref = event.data["question"], event.data.get("pref_level")
        r = E.search(self.index, q, ctx.content.bank.SYNONYMS, pref)
        results = [{"section": x["section"].id, "level": x["section"].level, "title": x["section"].title,
                    "score": round(x["raw"], 3)} for x in r["results"]]
        cur = ctx.con.execute(
            "INSERT INTO tutor_log (learner, question, pref_level, retrieved, abstain, confidence) VALUES (?,?,?,?,?,?)",
            (event.learner, q, pref, json.dumps(results), int(r["abstain"]), r["confidence"]))
        data = {"log_id": cur.lastrowid, "abstain": r["abstain"], "confidence": r["confidence"], "results": results}
        if not r["abstain"]:
            s = r["results"][0]["section"]
            check = ctx.content.items_for(s.id, "practice")
            data["answer"] = {"section": s.id, "level": s.level, "title": s.title, "body": s.body,
                              "example": s.example, "level_differs": bool(pref and s.level != pref),
                              "check_item": check[0].id if check else None}
        return Decision(self.name, "abstained: no reliable section" if r["abstain"]
                        else f"-> {results[0]['section']} (L{results[0]['level']}), confidence {r['confidence']:.0%}", data)

    def on_llm_requested(self, event, ctx):
        prepared = ctx.decisions["ethics"].data
        try:
            text, info = llm.generate(prepared["prompt"], prepared["sections"])
        except Exception as e:  # provider not configured or unreachable: say so, never invent
            return Decision(self.name, f"LLM unavailable: {e}", {"error": str(e)}, stop=True)
        return Decision(self.name, f"generated with {info['provider']}", {"text": text, **info})
