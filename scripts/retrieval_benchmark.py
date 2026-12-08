"""Study 1 starter: does the tutor find the right section, and abstain when it should?

Input: a CSV with columns question, expected_section (empty = the tutor should abstain),
pref_level (optional) and category (in_scope / cross_level / out_of_scope).

    python scripts/retrieval_benchmark.py benchmarks/dev_questions.csv

IMPORTANT: benchmarks/dev_questions.csv was written by the content author and is only for
development. The paper's benchmark (120 questions) must be written by someone else.

Outputs precision@1, recall@3, false-match rate and abstention accuracy with 95% bootstrap
confidence intervals, plus a file listing every miss for the error analysis.
"""
import argparse
import csv
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from datapass import engine as E             # noqa: E402
from datapass.content import get_content     # noqa: E402

C = get_content()


def evaluate(rows, min_score=None):
    if min_score is not None:
        E.TUT["min_score"] = min_score
    idx = E.build_index(C.bank.SECTIONS)
    out = []
    for r in rows:
        pref = int(r["pref_level"]) if r.get("pref_level") else None
        res = E.search(idx, r["question"], C.bank.SYNONYMS, pref)
        ids = [x["section"].id for x in res["results"]]
        exp = (r.get("expected_section") or "").strip()
        out.append({**r, "abstain": res["abstain"], "top": None if res["abstain"] else ids[0], "top3": ids,
                    "hit1": bool(exp) and not res["abstain"] and ids[0] == exp,
                    "hit3": bool(exp) and exp in ids,
                    "false_match": not exp and not res["abstain"],
                    "correct_abstain": not exp and res["abstain"]})
    return out


def metrics(res):
    ins = [r for r in res if r.get("expected_section")]
    oos = [r for r in res if not r.get("expected_section")]
    m = {"n_in_scope": len(ins), "n_out_of_scope": len(oos)}
    m["precision_at_1"] = sum(r["hit1"] for r in ins) / len(ins) if ins else None
    m["recall_at_3"] = sum(r["hit3"] for r in ins) / len(ins) if ins else None
    m["false_match_rate"] = sum(r["false_match"] for r in oos) / len(oos) if oos else None
    m["abstention_accuracy"] = sum(r["correct_abstain"] for r in oos) / len(oos) if oos else None
    return m


def bootstrap(res, key, reps=2000, seed=1):
    rng = random.Random(seed)
    vals = []
    for _ in range(reps):
        sample = [rng.choice(res) for _ in res]
        v = metrics(sample)[key]
        if v is not None:
            vals.append(v)
    vals.sort()
    return (vals[int(0.025 * len(vals))], vals[int(0.975 * len(vals)) - 1]) if vals else (None, None)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("questions")
    ap.add_argument("--out-dir", default=str(ROOT / "results"))
    a = ap.parse_args()
    rows = list(csv.DictReader(open(a.questions, encoding="utf-8")))
    out = Path(a.out_dir)
    out.mkdir(parents=True, exist_ok=True)
    original = E.TUT["min_score"]
    summary = []
    for label, thr in (("with_threshold", original), ("without_threshold", 0.0)):
        res = evaluate(rows, thr)
        m = metrics(res)
        for k in ("precision_at_1", "recall_at_3", "false_match_rate", "abstention_accuracy"):
            lo, hi = bootstrap(res, k)
            summary.append({"condition": label, "metric": k, "value": m[k], "ci_low": lo, "ci_high": hi})
        if label == "with_threshold":
            with open(out / "retrieval_misses.csv", "w", newline="", encoding="utf-8") as f:
                w = csv.writer(f)
                w.writerow(["question", "expected_section", "got", "top3"])
                for r in res:
                    if (r.get("expected_section") and not r["hit1"]) or r["false_match"]:
                        w.writerow([r["question"], r.get("expected_section"), r["top"] or "ABSTAIN", " ".join(r["top3"])])
    E.TUT["min_score"] = original
    with open(out / "retrieval_results.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(summary[0]))
        w.writeheader()
        w.writerows(summary)
    for s in summary:
        print(f"{s['condition']:18} {s['metric']:20} {s['value']}  95% CI [{s['ci_low']}, {s['ci_high']}]")
    print("written:", out / "retrieval_results.csv", "and", out / "retrieval_misses.csv")


if __name__ == "__main__":
    main()
