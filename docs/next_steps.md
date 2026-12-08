# Next steps for the student

The starter already has a working web app, the eight agents, the demo and the study scripts. The work left is to understand it, harden it and run the studies. Each task ends with a check.

## Week 1: run it and understand it
- [ ] Put the repository on GitHub (`gh repo create datapass --private --source=. --push`) and add your supervisor.
- [ ] Run the demo (`python scripts/run_demo.py`) and follow `docs/demo_script.md` alone. Done when you can give the demo without notes.
- [ ] Run `pytest` (44 passed). Change `k_shrink` in `config.json` to 9, watch which tests fail and why, then change it back.
- [ ] Read in this order: `README.md` → `docs/agents.md` → `datapass/service.py` → `datapass/agents/orchestrator.py` → one agent file → `datapass/engine.py`. Bring three questions to the Monday check-in.

## Week 2: content and interface
- [ ] Grow the content bank towards 100 sections and 200 items in `scripts/build_content.py`, with your supervisor checking every new item. The script must pass (every code item runs) and the audit must pass.
- [ ] Improve the web app where the demo rehearsal showed hesitation (write down each one first).
- [ ] Connect the real LLM chosen by your supervisor (`config.json` → `llm`), pin the model version, and test the comparison screen.

## Weeks 3-4: experiments (after tagging `v1.0-experiments`)
- [ ] Study 1: run `scripts/retrieval_benchmark.py` on the 120 questions written by the second person; add a bar chart with error bars.
- [ ] Study 2: extend `scripts/simulate_diagnostic.py` with sweeps over `k_shrink` and the step constant, 1,000 learners, and a figure of RMSE against items.
- [ ] Study 3: a script that runs both tutor modes on the 120 questions and exports a blinded rating sheet; a second script that computes weighted kappa.
- [ ] Study 4: dry-run the Evaluation screen with two volunteers.

## Week 5: release
- [ ] One command reproduces every table and figure; anonymous copy for review; Zenodo DOI; architecture figure; technical appendix.
