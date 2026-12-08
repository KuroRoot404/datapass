# The agents

An **agent** here is a module with one job. The **orchestrator** (`datapass/agents/orchestrator.py`) receives an **event**, decides which agents act on it and in which order, passes each agent the decisions taken before it, and logs every decision in the `events` and `agent_log` tables. The Agents Center screen shows that log.

All pedagogical decisions use transparent rules. Only the Tutor's optional mode calls a language model, and its output never changes a score.

## The eight agents

| Agent | File | Job | How it decides |
| --- | --- | --- | --- |
| Profile | `profile.py` | Learner model: mastery per competency and section, the four Ready checks, study randomisation | Rules over the learner's evidence (last 20 answers, latest 8 weighted 70%) |
| Diagnostic | `diagnostic.py` | Chooses the next diagnostic item, estimates ability and its uncertainty, stops when confident | 1PL item response model, largest-SE competency first, stop at SE < 0.75 (2 to 4 items each) |
| Tutor | `tutor.py` | Finds the section that repairs a misconception or answers a question, at any level; transfer item; abstains when nothing fits | BM25 retrieval with a relevance threshold; optional grounded LLM |
| Evaluator | `evaluator.py` | Grades answers, links wrong options and common wrong values to misconceptions, scores code explanations, stores evidence first | Deterministic rules and a visible rubric |
| Planner | `planner.py` | Schedules reviews, builds the daily session (adaptive or fixed arm) | SM-2 and priority rules |
| Motivational | `motivational.py` | One nudge a day when the learner has not practised; records the response | Simple policy; never changes a score (tested) |
| Collaborative | `collaborative.py` | Matches a help request with a consenting group member strong in that competency | Mastery ≥ 0.8 over ≥ 5 answers; shares only competency, minutes and task |
| Ethics | `ethics.py` | Consent checks, data minimisation, LLM prompt preparation and citation checks | Guardrail rules; can stop a chain |

## Events and routes

| Event | Agents, in order |
| --- | --- |
| `answer_submitted` (correct) | Evaluator → Profile → Planner |
| `answer_submitted` (wrong) | Evaluator → Tutor → Planner → Profile → Ethics |
| `diagnostic_started` | Diagnostic |
| `diagnostic_answer` | Evaluator → Diagnostic → Profile |
| `interpretation_submitted` | Evaluator → Tutor → Planner → Ethics |
| `question_asked` | Tutor → Ethics |
| `llm_requested` | Ethics (prepare a minimal prompt) → Tutor (call the model) → Ethics (check citations) |
| `review_rated` | Planner → Profile |
| `day_started` | Profile → Planner → Motivational |
| `nudge_response` | Motivational |
| `help_requested` / `help_response` | Ethics → Collaborative |
| `study_consent` | Ethics → Profile |
| `study_test` | Evaluator → Ethics |

An agent can stop a chain (for example, Ethics blocks a help request without consent). Each agent's database writes are committed as soon as it finishes, so the evidence stored by the Evaluator survives even if a later agent fails; a test checks this.

## Adding or changing an agent

1. Add a method `on_<event_kind>(self, event, ctx)` that returns a `Decision(agent, summary, data)`.
2. Add the agent to the route in `ROUTES` (orchestrator.py).
3. Write a test in `tests/test_agents.py` that checks the chain and what the agent may **not** do.
4. Keep formulas in `engine.py`: agents call the engine, they never copy its rules.
