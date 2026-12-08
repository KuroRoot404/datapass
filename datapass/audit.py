"""Content audit: checks the bank for broken links and missing pieces.

Run:  python -m datapass.audit                 (checks data/datapass_content_bank.json)
      python -m datapass.audit path/to/file.json
Exit code 0 = all checks passed, 1 = problems found.
"""
import re
import sys
from collections import Counter
from typing import List

from .content import load_bank
from .schema import ContentBank


def audit(bank: ContentBank) -> List[str]:
    problems: List[str] = []
    sec = {s.id: s for s in bank.SECTIONS}
    mis = bank.MISCONCEPTIONS

    # 1. every item's section exists
    for it in bank.ITEMS:
        if it.section not in sec:
            problems.append(f"Item {it.id}: section {it.section} does not exist")

    for it in bank.ITEMS:
        if it.type == "mcq":
            opts = it.options or []
            # 2. exactly one correct option
            n_ok = sum(o.ok for o in opts)
            if n_ok != 1:
                problems.append(f"Item {it.id}: has {n_ok} correct options (needs exactly 1)")
            # 3. every wrong option has a known misconception
            for o in opts:
                if not o.ok and not o.mis:
                    problems.append(f"Item {it.id}: wrong option '{o.t[:40]}' has no misconception")
                elif not o.ok and o.mis not in mis:
                    problems.append(f"Item {it.id}: misconception {o.mis} is not in the catalogue")
        else:
            if it.answer is None:
                problems.append(f"Item {it.id}: numeric item has no answer")
            for w in it.wrong:
                if w.mis not in mis:
                    problems.append(f"Item {it.id}: misconception {w.mis} is not in the catalogue")
        # practice items should offer a hint; transfer items must not
        if it.role == "practice" and not it.hint:
            problems.append(f"Item {it.id}: practice item has no hint")
        if it.role == "transfer" and it.hint:
            problems.append(f"Item {it.id}: transfer item must not have a hint")

    # 4. every misconception points to an existing section
    for k, m in mis.items():
        if m.section not in sec:
            problems.append(f"Misconception {k}: section {m.section} does not exist")

    # 5. every section has a practice and a transfer item
    for s in bank.SECTIONS:
        roles = {i.role for i in bank.ITEMS if i.section == s.id}
        for role in ("practice", "transfer"):
            if role not in roles:
                problems.append(f"Section {s.id}: no {role} item")
        if s.comp not in bank.COMPS:
            problems.append(f"Section {s.id}: competency {s.comp} is not defined")

    # 6. no duplicate question text
    stems = Counter((i.stem + (i.code or "")).strip().lower() for i in bank.ITEMS)
    for it in bank.ITEMS:
        if stems[(it.stem + (it.code or "")).strip().lower()] > 1:
            problems.append(f"Item {it.id}: same question text as another item")

    # 7. interpretation tasks point to existing sections/misconceptions; regexes compile
    for t in bank.TASKS:
        for e in t.elements:
            if e.section not in sec:
                problems.append(f"Task {t.id}: element '{e.label}' points to missing section {e.section}")
            try:
                re.compile(e.re)
            except re.error as err:
                problems.append(f"Task {t.id}: bad regular expression in '{e.label}': {err}")
        for m in t.misconceptions:
            if m.mis not in mis:
                problems.append(f"Task {t.id}: misconception {m.mis} is not in the catalogue")

    # duplicate ids
    for kind, ids in (("section", [s.id for s in bank.SECTIONS]), ("item", [i.id for i in bank.ITEMS])):
        for k, n in Counter(ids).items():
            if n > 1:
                problems.append(f"Duplicate {kind} id {k}")
    return problems


def main(argv=None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    bank = load_bank(argv[0] if argv else None)
    problems = audit(bank)
    if problems:
        print(f"{len(problems)} problem(s) found:")
        for p in problems:
            print("  -", p)
        return 1
    print(f"All checks passed: {len(bank.SECTIONS)} sections, {len(bank.ITEMS)} items, "
          f"{len(bank.MISCONCEPTIONS)} misconceptions, {len(bank.TASKS)} tasks.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
