"""End-to-end tests through the HTTP API and the web app routes, on temporary databases."""
import pytest
from fastapi.testclient import TestClient

from datapass import db
from datapass import queries as Q
from datapass.api import create_app
from datapass.content import get_content

C = get_content()


@pytest.fixture()
def client(tmp_path, monkeypatch):
    day = {"n": 740000}
    monkeypatch.setattr(db, "today", lambda: day["n"])
    c = TestClient(create_app(tmp_path / "test.db", demo=False))
    c.day = day
    return c


def make_learner(client, name="Test learner"):
    return client.post("/api/learners", json={"name": name}).json()["id"]


def test_load_content_is_idempotent(tmp_path):
    con = db.connect(tmp_path / "x.db")
    db.load_content(con)
    assert db.load_content(con) == {"sections": 25, "items": 50, "misconceptions": len(C.misconceptions), "tasks": 6}


def test_web_app_is_served(client):
    assert client.get("/", follow_redirects=False).headers["location"] == "/app/"
    page = client.get("/app/")
    assert page.status_code == 200 and "app.js" in page.text
    assert client.get("/app/app.js").status_code == 200


def test_remediation_loop_over_http(client):
    lid = make_learner(client)
    r = client.post(f"/api/learners/{lid}/answers", json={"item": "WRG-07", "answer": "2"}).json()
    assert r["ok"] is False and r["remediation"]["target"] == "WRG-L3-S04" and r["transfer_item"] == "WRG-08"
    assert client.get(f"/api/learners/{lid}/reviews").json()["due"] == []
    client.day["n"] += 1
    assert [d["section"] for d in client.get(f"/api/learners/{lid}/reviews").json()["due"]] == ["WRG-L3-S04"]
    assert client.get(f"/api/learners/{lid}/events").json()[0]["chain"].startswith("evaluator -> tutor")


def test_mcq_answers_use_the_shuffled_order(client):
    lid = make_learner(client)
    it = C.items["WRG-09"]
    shown = Q.to_display_index("WRG-09", next(i for i, o in enumerate(it.options) if o.ok))
    assert client.post(f"/api/learners/{lid}/answers", json={"item": "WRG-09", "answer": shown}).json()["ok"]


def test_full_diagnostic(client):
    lid = make_learner(client)
    d = client.post(f"/api/learners/{lid}/diagnostic").json()
    n = 0
    while not d["done"]:
        it = d["current_item"]
        d = client.post(f"/api/learners/{lid}/diagnostic/answer",
                        json={"answer": 0 if it["type"] == "mcq" else "1"}).json()
        n += 1
    assert 10 <= n <= 20 and set(d["competencies"]) == set(C.comps)


def test_tutor_llm_and_preference(client):
    r = client.post("/api/tutor", json={"question": "how do I handle NaN values in a column", "pref_level": 2}).json()
    assert not r["abstain"] and r["answer"]["section"] == "WRG-L2-S03"
    l = client.post(f"/api/tutor/{r['log_id']}/llm").json()
    assert l["provider"] == "mock" and l["cited"][0] == "WRG-L2-S03"
    assert client.post(f"/api/tutor/{r['log_id']}/preference", json={"preference": "extractive"}).json()["ok"]


def test_explanations_analytics_agents(client):
    lid = make_learner(client)
    g = client.post(f"/api/learners/{lid}/explanations",
                    json={"task": "T4", "text": "Product B is three times better than product A."}).json()
    assert "M-AXIS-TRUNC" in g["misFound"] and "VIZ-L2-S02" in g["linked_sections"]
    client.post(f"/api/learners/{lid}/answers", json={"item": "PY-03", "answer": 0})
    a = client.get(f"/api/learners/{lid}/analytics").json()
    assert a["answers"] == 1 and len(a["calendar"]) == 28
    agents = client.get(f"/api/agents?learner={lid}").json()
    assert len(agents) == 8 and sum(x["interventions"] for x in agents) > 0


def test_study_flow_and_sus(client):
    lid = make_learner(client)
    assert client.post(f"/api/learners/{lid}/study/consent", json={"agree": True}).json()["arm"] in ("adaptive", "fixed")
    form = client.get("/api/study/forms/pre").json()
    assert len(form) == 10 and all("answer" not in f for f in form)
    s = client.post(f"/api/learners/{lid}/study/pre", json={"answers": [0] * 10}).json()
    assert 0 <= s["score"] <= 10
    assert client.post(f"/api/learners/{lid}/sus", json={"answers": [5, 1] * 5, "satisfaction": 4}).json()["sus"] == 100
    exp = client.get(f"/api/learners/{lid}/export").json()
    assert exp["pretest"] == s["score"] and exp["sus"] == 100


def test_demo_reset_only_in_demo_mode(client, tmp_path):
    assert client.post("/api/demo/reset").status_code == 403
    demo = TestClient(create_app(tmp_path / "demo.db", demo=True))
    r = demo.post("/api/demo/reset").json()
    assert r["seeded"] and r["counts"]["learners"] == 3 and r["counts"]["evidence"] > 100
    names = [l["name"] for l in demo.get("/api/learners").json()]
    assert all("(demo" in n for n in names)
    again = demo.post("/api/demo/reset").json()
    assert again["counts"] == r["counts"]                 # deterministic
