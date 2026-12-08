"""Study 2 starter: how many items does the adaptive diagnostic need, and how accurate is it?

Simulated learners have a true ability theta per competency (uniform on 1-4). Their answers are
drawn from the same 1PL model the engine uses. We compare:
  - adaptive: the DataPass diagnostic (largest-SE competency, closest-difficulty item, SE stop)
  - fixed:    the same number of items, asked in bank order, round-robin over competencies
Both use the same ability update, so only the item choice and the stopping rule differ.

    python scripts/simulate_diagnostic.py --learners 1000 --seed 1 --se-stop 0.6 0.75 0.9

Writes results/diagnostic_simulation.csv. TODO for the paper (Phase 4): add the k and step sweeps,
bootstrap confidence intervals and the RMSE-versus-items figure.
"""
import argparse
import csv
import math
import random
import sys
from pathlib import Path
from statistics import mean

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from datapass import engine as E             # noqa: E402
from datapass.content import get_content     # noqa: E402

C = get_content()
ITEMS = [E.DiagItem(i.id, C.comp_of(i.id), i.section, i.role, C.level_of(i.id)) for i in C.bank.ITEMS]


def answer(rng, theta, d):
    return 1 if rng.random() < E.logistic(theta, d) else 0


def run_adaptive(rng, truth):
    st, n = E.new_diag(C.comps), 0
    while (step := E.next_diag_item(st, ITEMS, lambda it: it.level)):
        comp, it = step
        st = E.update_diag(st, comp, it.level, answer(rng, truth[comp], it.level), it.section)
        n += 1
    return {c: st[c].theta for c in C.comps}, n


def run_fixed(rng, truth, n_items):
    st = E.new_diag(C.comps)
    queues = {c: [it for it in ITEMS if it.comp == c and it.role == "practice"] for c in C.comps}
    k = 0
    while k < n_items:
        for c in C.comps:
            if k >= n_items:
                break
            q = queues[c]
            it = q[(st[c].n) % len(q)]
            st = E.update_diag(st, c, it.level, answer(rng, truth[c], it.level), it.section)
            k += 1
    return {c: st[c].theta for c in C.comps}


def summarise(rows):
    err = [r["est"] - r["true"] for r in rows]
    return {"rmse": math.sqrt(mean(e * e for e in err)), "bias": mean(err),
            "level_accuracy": mean(1.0 if E.level_of(r["est"]) == E.level_of(r["true"]) else 0.0 for r in rows)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--learners", type=int, default=1000)
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--se-stop", type=float, nargs="+", default=[E.DIAG["se_stop"]])
    ap.add_argument("--out", default=str(ROOT / "results" / "diagnostic_simulation.csv"))
    a = ap.parse_args()
    out_rows = []
    original = E.DIAG["se_stop"]
    for se_stop in a.se_stop:
        E.DIAG["se_stop"] = se_stop
        rng = random.Random(a.seed)
        ad, fx, lengths = [], [], []
        for _ in range(a.learners):
            truth = {c: 1 + 3 * rng.random() for c in C.comps}
            est, n = run_adaptive(rng, truth)
            lengths.append(n)
            ad += [{"true": truth[c], "est": est[c]} for c in C.comps]
            est_f = run_fixed(rng, truth, n)
            fx += [{"true": truth[c], "est": est_f[c]} for c in C.comps]
        for name, rows in (("adaptive", ad), ("fixed", fx)):
            s = summarise(rows)
            out_rows.append({"se_stop": se_stop, "method": name, "mean_items": round(mean(lengths), 2),
                             **{k: round(v, 4) for k, v in s.items()}})
    E.DIAG["se_stop"] = original
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    with open(a.out, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(out_rows[0]))
        w.writeheader()
        w.writerows(out_rows)
    for r in out_rows:
        print(r)
    print("written:", a.out)


if __name__ == "__main__":
    main()
