"""Readable unit tests: each one states a rule from the design spec."""
import copy
import json

import pytest

from datapass import engine as E
from datapass import queries as Q
from datapass.audit import audit
from datapass.config import path
from datapass.content import get_content, load_bank
from datapass.schema import ContentBank

C = get_content()


# ---------------------------------------------------------------- content
def test_bank_sizes():
    b = C.bank
    assert (len(b.SECTIONS), len(b.ITEMS), len(b.TASKS)) == (25, 50, 6)
    assert len(b.MISCONCEPTIONS) >= 30
    assert set(b.COMPS) == {"PY", "WRG", "VIZ", "MLW", "EVL"}


def test_audit_passes_on_real_bank():
    assert audit(C.bank) == []


@pytest.mark.parametrize("breakage, expected", [
    ("delete_section", "does not exist"),
    ("remove_mis", "has no misconception"),
    ("two_correct", "has 2 correct options"),
])
def test_audit_catches_broken_content(breakage, expected):
    bad = copy.deepcopy(json.loads(path("content_file").read_text()))
    first_mcq = next(i for i in bad["ITEMS"] if i["type"] == "mcq")
    if breakage == "delete_section":
        bad["SECTIONS"] = [s for s in bad["SECTIONS"] if s["id"] != "WRG-L3-S04"]
    elif breakage == "remove_mis":
        next(o for o in first_mcq["options"] if not o.get("ok")).pop("mis")
    else:
        for o in first_mcq["options"]:
            o["ok"] = True
        first_mcq["options"] = first_mcq["options"][:2]
    problems = audit(ContentBank.model_validate(bad))
    assert any(expected in p for p in problems), problems


def test_schema_rejects_unknown_item_type(tmp_path):
    raw = json.loads(path("content_file").read_text())
    raw["ITEMS"][0]["type"] = "xyz"
    f = tmp_path / "bad.json"
    f.write_text(json.dumps(raw))
    with pytest.raises(Exception):
        load_bank(f)


def test_options_are_shuffled_but_mapped_back():
    positions = set()
    for it in C.bank.ITEMS:
        if it.type != "mcq":
            continue
        key = next(i for i, o in enumerate(it.options) if o.ok)
        shown = Q.to_display_index(it.id, key)
        positions.add(shown)
        assert Q.public_item(it.id)["options"][shown] == it.options[key].t
        assert Q.to_original_answer(it.id, shown) == key
    assert positions == {0, 1, 2}          # the key is not always in the same place


def test_public_item_hides_answers():
    pub = Q.public_item("WRG-09")
    assert "answer" not in pub and all(isinstance(o, str) for o in pub["options"])


# ---------------------------------------------------------------- engine rules
def test_shrinkage_halfway_at_k_attempts():
    assert E.item_difficulty(2, 8, 8) == pytest.approx(0.5 * 4 + 0.5 * 2)


def test_mastery_weights_recent_answers_70_percent():
    ev = [E.Evidence("I", ok=i >= 12) for i in range(20)]
    assert E.mastery(ev) == pytest.approx(0.7)


def test_ready_needs_all_four_checks():
    ev = [E.Evidence("A", True), E.Evidence("B", True), E.Evidence("A", True), E.Evidence("B", True, transfer=True)]
    assert E.section_state(ev)["key"] == "ready"
    assert E.section_state([E.Evidence(e.item, e.ok) for e in ev])["key"] == "almost"


def test_sm2_wrong_answer_resets_to_tomorrow():
    r = E.sm2(E.sm2(None, 4, 100), 4, 101)
    assert r.interval == 6
    r = E.sm2(r, 1, 200)
    assert (r.interval, r.reps, r.due) == (1, 0, 201)


def test_wrong_option_routes_to_misconception_section():
    it = C.items["WRG-07"]
    assert E.grade_item(it, "2")["mis"] == "M-JOIN-ROWS"
    assert C.misconceptions["M-JOIN-ROWS"].section == "WRG-L3-S04"
    assert E.grade_item(C.items["EVL-05"], "0,8")["ok"]


def test_tutor_abstains_out_of_scope_and_ignores_level_filter():
    idx = E.build_index(C.bank.SECTIONS)
    assert E.search(idx, "how do I repair an interplanetary rocket engine", C.bank.SYNONYMS)["abstain"]
    r = E.search(idx, "what does an ROC AUC of 0.5 mean", C.bank.SYNONYMS, pref_level=1)
    assert not r["abstain"] and r["results"][0]["section"].level == 4


def test_diagnostic_stops_between_10_and_20_items():
    items = [E.DiagItem(i.id, C.comp_of(i.id), i.section, i.role, C.level_of(i.id)) for i in C.bank.ITEMS]
    st, n = E.new_diag(C.comps), 0
    while (step := E.next_diag_item(st, items, lambda x: x.level)):
        comp, it = step
        st = E.update_diag(st, comp, it.level, 1, it.section)
        n += 1
    assert 10 <= n <= 20
