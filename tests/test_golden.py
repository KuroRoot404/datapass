"""Golden tests: the Python engine must reproduce the JavaScript prototype exactly.

The expected values in tests/golden/ were produced by reference/make_golden.js.
If you change a formula on purpose, change it in BOTH engines and regenerate the files.
"""
import json
from pathlib import Path

import pytest

from datapass import engine as E
from datapass.content import get_content

G = Path(__file__).parent / "golden"
C = get_content()
TOL = 1e-9


def golden(name):
    return json.loads((G / f"{name}.json").read_text())


def close(a, b):
    return a == b or (a is not None and b is not None and abs(a - b) <= TOL)


def test_difficulty():
    for g in golden("difficulty"):
        assert close(E.item_difficulty(g["level"], g["n"], g["errors"]), g["out"]), g


def test_mastery_and_states():
    for g in golden("mastery"):
        ev = [E.Evidence(**e) for e in g["ev"]]
        assert close(E.mastery(ev), g["mastery"]), g
        st = E.section_state(ev)
        assert st["key"] == g["state"]["key"]
        assert st.get("checks") == g["state"].get("checks")
        assert close(st.get("m"), g["state"].get("m"))


def test_sm2():
    for seq in golden("sm2"):
        r = None
        for step in seq:
            r = E.sm2(r, step["q"], step["day"])
            o = step["out"]
            assert (r.interval, r.reps, r.due) == (o["interval"], o["reps"], o["due"]), step
            assert close(r.ef, o["ef"])


def test_grade_item():
    for g in golden("grade_item"):
        it = C.items[g["item"]]
        out = E.grade_item(it, g["answer"])
        assert out["ok"] == g["out"]["ok"], g
        assert out["mis"] == g["out"]["mis"], g
        assert out.get("invalid", False) == g["out"].get("invalid", False), g


def test_interpretation():
    for g in golden("interpretation"):
        out = E.grade_interpretation(C.tasks[g["task"]], g["text"])
        exp = g["out"]
        assert out["score"] == exp["score"], (g["task"], g["text"])
        assert out["words"] == exp["words"]
        assert [e["hit"] for e in out["elements"]] == [e["hit"] for e in exp["elements"]]
        assert out["misFound"] == [m["mis"] for m in exp["misFound"]]


@pytest.fixture(scope="module")
def index():
    return E.build_index(C.bank.SECTIONS)


def test_search(index):
    for g in golden("search"):
        out = E.search(index, g["q"], C.bank.SYNONYMS, g["pref"])
        exp = g["out"]
        assert out["query"] == exp["query"], g["q"]
        assert out["abstain"] == exp["abstain"], g["q"]
        assert [r["section"].id for r in out["results"]] == [r["id"] for r in exp["results"]], g["q"]
        for a, b in zip(out["results"], exp["results"]):
            assert close(a["raw"], b["raw"]) and a["strongHits"] == b["strongHits"]
        assert close(out["confidence"], exp["confidence"])


def test_diagnostic_replay():
    """Replay each simulated learner's answers; Python must pick the same items and reach the same estimates."""
    items = [E.DiagItem(i.id, C.comp_of(i.id), i.section, i.role, C.level_of(i.id)) for i in C.bank.ITEMS]
    for run in golden("diagnostic"):
        st = E.new_diag(C.comps)
        for step in run["steps"]:
            comp, it = E.next_diag_item(st, items, lambda x: x.level)
            assert (comp, it.id) == (step["comp"], step["item"])
            st = E.update_diag(st, comp, it.level, step["y"], it.section)
            c = st[comp]
            assert close(c.theta, step["theta"]) and close(c.info, step["info"]) and c.done == step["done"]
        assert E.next_diag_item(st, items, lambda x: x.level) is None
        for comp, f in run["final"].items():
            assert close(st[comp].theta, f["theta"]) and E.level_of(st[comp].theta) == f["level"]
