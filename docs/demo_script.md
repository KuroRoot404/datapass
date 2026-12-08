# Five-minute demo script

Start with `python scripts/run_demo.py`. You are logged in as **Maya (demo)**. Every screen shows the "DEMO · synthetic data" bar.

| Step | Screen | Click | Say |
| --- | --- | --- | --- |
| 1 | Today | Nothing yet | "The Planner built Maya's session from her evidence: reviews due, her weakest section, a missing transfer. The Motivational agent offers one nudge, logged separately from scores." |
| 2 | Training | Wrangling → *Joins and row counts* → type **2** → Check | "Wrong. The Evaluator recognised a known misconception: expecting a join to keep one row per key. The chain evaluator → tutor → planner → profile → ethics sent her to the exact section and scheduled a review for tomorrow." |
| 3 | Training | **Do the transfer question** → type **4** → Check | "Same idea, new context, no hint. A section only becomes Ready with a transfer success." |
| 4 | Ask the tutor | Choose **L1 preferred**, ask *What does an ROC AUC of 0.5 mean?* | "Level is a preference, not a filter: the answer comes from an L4 section, and the tutor says so." |
| 5 | Ask the tutor | Ask *How do I repair a rocket engine?* | "Nothing in the library fits, so the tutor declines instead of inventing a source." |
| 6 | Ask the tutor | Ask *Is accuracy enough for rare fraud?* → **Compare with the LLM** → pick a preference | "The optional LLM only sees the question and the retrieved sections. Ethics checks every citation. The preference is logged for the comparison study." (The default provider is an offline mock: say so.) |
| 7 | Code explanations | *A chart that exaggerates* → type "Product B is three times better than product A." → Submit | "The rubric shows each missing point and flags the misconception, with links to the sections." |
| 8 | My path | Scroll to Model evaluation | "Ready needs four checks: 80% mastery, two distinct items, one success without a hint, one transfer." |
| 9 | Peer help | Ask for help in *Model evaluation*, task "precision vs recall" | "The Collaborative agent proposes Leo, because he is strong there and consented. Nothing is shared yet." |
| 10 | Account → switch to **Leo** → Peer help | **Accept** | "Only the competency, duration and task are shared: never answers or scores." |
| 11 | AI agents | Scroll the log | "Every decision of every agent, in order, with its reason." |
| 12 | Evaluation (as **Sam**) | Give consent → pretest → export | "Random assignment to the adaptive or fixed arm; only aggregates are exported." |

To start again: **Account → Reset the demo**.
