"""Tests for the agents and the orchestrator: who acts, in which order, and what they may not do."""
import json
import random

import pytest

from datapass import db, llm
from datapass import queries as Q
from datapass.agents import ROUTES, Event, Orchestrator
from datapass.content import get_content
from datapass.service import Service

C = get_content()


@pytest.fixture()
def svc(tmp_path, monkeypatch):
    day = {"n": 740000}
    monkeypatch.setattr(db, "today", lambda: day["n"])
    con = db.connect(tmp_path / "t.db")
    db.load_content(con)
    s = Service(con)
    s.day = day
    return s


def shown(item_id, correct=True):
    it = C.items[item_id]
    if it.type == "num":
        return str(it.answer) if correct else str(it.wrong[0].v)
    idx = next(i for i, o in enumerate(it.options) if o.ok == correct)
    return Q.to_display_index(item_id, idx)


def test_eight_agents_and_every_route_uses_known_agents(svc):
    names = {a["name"] for a in svc.orc.describe()}
    assert names == {"profile", "diagnostic", "tutor", "evaluator", "planner", "motivational", "collaborative", "ethics"}
    for kind, route in ROUTES.items():
        assert set(route(type("C", (), {"decisions": {}, "get": lambda *a: None})())) <= names, kind


def test_wrong_answer_chain_and_log(svc):
    lid = svc.create_learner("A")["id"]
    r = svc.submit_answer(lid, "WRG-07", "2")
    assert r["agents"] == ["evaluator", "tutor", "planner", "profile", "ethics"]
    assert r["misconception"]["id"] == "M-JOIN-ROWS" and r["remediation"]["target"] == "WRG-L3-S04"
    assert r["remediation"]["transfer_item"] == "WRG-08" and r["review"]["in_days"] == 1
    ev = svc.events(lid)[0]
    assert ev["chain"] == "evaluator -> tutor -> planner -> profile -> ethics"
    assert [s["agent"] for s in ev["steps"]] == r["agents"]


def test_correct_answer_chain(svc):
    lid = svc.create_learner("A")["id"]
    r = svc.submit_answer(lid, "WRG-07", "3")
    assert r["ok"] and r["agents"] == ["evaluator", "profile", "planner"]


def test_evidence_is_kept_when_a_later_agent_fails(svc, monkeypatch):
    lid = svc.create_learner("A")["id"]
    def boom(*a, **k):
        raise RuntimeError("planner down")
    monkeypatch.setattr(svc.orc.agents["planner"], "on_answer_submitted", boom)
    with pytest.raises(RuntimeError):
        svc.submit_answer(lid, "WRG-07", "2")
    assert svc.con.execute("SELECT COUNT(*) FROM evidence WHERE learner = ?", (lid,)).fetchone()[0] == 1
    assert svc.events(lid)[0]["summary"].endswith("(failed)")


def test_section_reaches_ready_only_with_transfer(svc):
    lid = svc.create_learner("A")["id"]
    for _ in range(3):
        svc.submit_answer(lid, "WRG-09", shown("WRG-09"))
    state = {p["section"]: p for p in svc.path(lid)}["WRG-L3-S05"]
    assert state["key"] == "almost"
    svc.submit_answer(lid, "WRG-10", shown("WRG-10"))
    assert {p["section"]: p for p in svc.path(lid)}["WRG-L3-S05"]["key"] == "ready"


def test_nudges_never_change_scores(svc):
    lid = svc.create_learner("A")["id"]
    svc.submit_answer(lid, "PY-01", shown("PY-01", False))
    svc.day["n"] += 1
    before = (Q.mastery_by_comp(svc.con, lid), svc.path(lid))
    t = svc.today(lid)
    assert t["nudge"] and "review" in t["nudge"]["message"]
    svc.nudge_response(lid, t["nudge"]["id"], "dismissed")
    assert (Q.mastery_by_comp(svc.con, lid), svc.path(lid)) == before
    assert svc.today(lid)["nudge"] is None        # one nudge a day, and it was answered


def test_peer_help_needs_consent_and_shares_only_three_fields(svc):
    a, b, c = (svc.create_learner(n)["id"] for n in "ABC")
    g = svc.create_group("G")["id"]
    assert svc.request_help(a, "EVL")["allowed"] is False                # not in a group
    svc.join_group(g, a, True)
    svc.join_group(g, b, True)
    svc.join_group(g, c, False)                                          # member without consent
    assert svc.request_help(a, "EVL")["status"] == "no_helper"           # nobody strong enough yet
    for _ in range(3):
        for iid in ("EVL-03", "EVL-04"):
            svc.submit_answer(b, iid, shown(iid))
            svc.submit_answer(c, iid, shown(iid))
    r = svc.request_help(a, "EVL", 15, "precision vs recall")
    assert r["status"] == "pending" and r["helper"] == "B" and r["shared"] == ["competency", "minutes", "task"]
    assert svc.respond_help(c, r["request"], True)["allowed"] is False   # only the proposed helper may answer
    assert svc.respond_help(b, r["request"], True)["status"] == "accepted"


def test_llm_mode_is_grounded_and_private(svc):
    lid = svc.create_learner("Ana Example")["id"]
    q = svc.ask_tutor(lid, "is 99% accuracy good when fraud is rare? mail me at ana@example.com", 2)
    out = svc.ask_llm(q["log_id"])
    assert out["agents"] == ["ethics", "tutor", "ethics"] and out["provider"] == "mock"
    assert out["cited"] and out["outside"] == []
    prompt = llm.build_prompt(llm.sanitize("mail me at ana@example.com or +33 6 12 34 56 78"), [])
    assert "ana@example.com" not in prompt and "[email]" in prompt and "[phone]" in prompt
    oos = svc.ask_tutor(lid, "best pizza recipe")
    assert oos["abstain"] and svc.ask_llm(oos["log_id"])["abstained"]


def test_llm_citation_outside_retrieved_set_is_flagged():
    check = llm.validate_citations("See [WRG-L2-S03] and [EVL-L2-S02]. Check: ...", ["WRG-L2-S03"])
    assert check == {"cited": ["WRG-L2-S03", "EVL-L2-S02"], "outside": ["EVL-L2-S02"], "abstained": False}


def test_unconfigured_llm_provider_fails_safely(svc, monkeypatch):
    monkeypatch.setenv("DATAPASS_LLM", "anthropic")
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    q = svc.ask_tutor(None, "difference between precision and recall")
    out = svc.ask_llm(q["log_id"])
    assert "ANTHROPIC_API_KEY" in out["error"]


def test_study_randomisation_and_aggregated_export(svc):
    lid = svc.create_learner("A")["id"]
    assert svc.consent(lid, agree=False)["allowed"] is False
    r = svc.consent(lid, agree=True, rng=random.Random(1))
    assert r["arm"] in ("adaptive", "fixed") and r["code"].startswith("DP-")
    form = svc.study_form("pre")
    svc.submit_study_test(lid, "pre", [0 if it["type"] == "mcq" else "1" for it in form])
    svc.submit_explanation(lid, "T6", "Perfect model, 100% accuracy.")
    exp = svc.aggregated_export(lid)
    assert exp["pretest"] is not None and "Perfect" not in json.dumps(exp)


def test_fixed_arm_follows_course_order(svc):
    lid = svc.create_learner("A")["id"]
    svc.con.execute("UPDATE learners SET study_arm = 'fixed' WHERE id = ?", (lid,))
    plan = svc.today(lid)["plan"]
    assert len(plan) == 1 and plan[0]["kind"] == "fixed" and plan[0]["section"] == C.bank.SECTIONS[0].id


def test_orchestrator_rejects_unknown_events(svc):
    with pytest.raises(ValueError):
        Orchestrator(svc.con).run(Event("dance", None))
