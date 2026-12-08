# DataPass

An adaptive learning companion for **introductory data science** (Python, pandas, visualisation, the machine learning workflow, model evaluation). It turns every answer into an explainable decision:

> answer → misconception → exact course section → transfer question in a new context → mastery update → spaced review (SM-2)

Eight specialised agents, coordinated by an orchestrator, take every decision with transparent rules and log it. An optional large language model only writes explanations from retrieved course sections, and never changes a score.

## Run the demo (about 5 minutes)

You need Python 3.10 or newer.

```bash
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
python scripts/run_demo.py         # seeds the demo and opens http://127.0.0.1:8765/
```

The demo uses its own database (`local-data/demo.db`) with three synthetic learners, all labelled "(demo)":
- **Maya**: three weeks of history, weak in model evaluation, reviews due today;
- **Leo**: strong everywhere, in the same study group as Maya (for the peer-help scenario);
- **Sam**: a new learner, for showing the diagnostic from the start.

**Account → Reset the demo** recreates exactly the same data. Follow `docs/demo_script.md` for a five-minute walkthrough.

## Run it for real

```bash
python -m datapass.audit           # check the content bank → "All checks passed"
python scripts/load_content.py     # fill local-data/datapass.db
pytest                             # → "44 passed"
uvicorn datapass.api:app --reload --port 8765
```

- Web app: http://127.0.0.1:8765/
- API reference, every endpoint can be tried from the browser: http://127.0.0.1:8765/docs

## The optional LLM

Set `llm.provider` in `config.json`:

| Provider | What it is | Setup |
| --- | --- | --- |
| `mock` (default) | Offline, deterministic stand-in that quotes the retrieved section with citations. For demos and tests; the interface labels it as a mock. | None |
| `anthropic` | Claude through the Anthropic API | `export ANTHROPIC_API_KEY=...`; pin the exact model in `llm.model` |
| `ollama` | A local open model through [Ollama](https://ollama.com) | Install Ollama, `ollama pull llama3.1:8b` |

You can also switch the provider for one run with `DATAPASS_LLM=anthropic`. Before any experiment, pin the model version and keep temperature at 0. Every call is logged with the provider, the model and a hash of the prompt.

## What is where

| Path | What it does |
| --- | --- |
| `config.json` | Every model parameter. Change one only with a written reason in the pull request. |
| `data/datapass_content_bank.json` | Content: 25 sections, 50 items, 34 misconceptions, 6 code explanation tasks |
| `scripts/build_content.py` | Source of truth for the content; **runs every code item** and fails if an answer key is wrong |
| `datapass/engine.py` | The learning rules (difficulty, diagnostic, mastery, SM-2, grading, rubric, tutor search). Pure functions. |
| `datapass/agents/` | The eight agents and the orchestrator; see `docs/agents.md` |
| `datapass/service.py` | One function per learner action; each becomes an event for the orchestrator |
| `datapass/api.py` | FastAPI endpoints and the web app at `/` |
| `datapass/llm.py` | Prompt, privacy filter, citation check and the three providers |
| `datapass/demo.py` | Deterministic demo data, produced through the real agents |
| `web/` | The web app: plain HTML, CSS and JavaScript, no build step |
| `scripts/` | Demo launcher, content loading and building, study 1 and 2 scripts |
| `benchmarks/dev_questions.csv` | Development questions for the tutor (not for the paper) |
| `reference/` | The JavaScript reference engine and the golden-file generator |
| `tests/` | Content, engine, agents, API and golden tests |

## How the pieces fit

```
web/ (browser) ──HTTP──> api.py ──> service.py ──Event──> Orchestrator ──> 8 agents ──> engine.py (rules)
                                                               │                  │
                                                               └── events, agent_log ──> SQLite (evidence first)
```

The web app never computes a learning decision, and the engine never touches the database. This separation is what makes every decision testable and explainable.

## Studies for the paper

```bash
python scripts/retrieval_benchmark.py benchmarks/dev_questions.csv              # study 1 (development set)
python scripts/simulate_diagnostic.py --learners 1000 --se-stop 0.6 0.75 0.9     # study 2
```

The real study 1 benchmark must use questions written by someone who did not write the course sections, for example 120 Stack Overflow questions selected and labelled by a second person.

## Changing the content

Edit `scripts/build_content.py`, then:

```bash
pip install -r requirements-dev.txt
python scripts/build_content.py && python -m datapass.audit
node reference/make_golden.js && pytest
```

## Licences

Code: MIT (`LICENSE`). Content in `data/`: CC BY-SA 4.0 (`data/LICENSE`). Scores produced by DataPass are internal indicators for learning, not grades.
