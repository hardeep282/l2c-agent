# Phase 4 checkpoint

Phase 4 — Requirement extraction, the first and only LLM agent (MVP form)

**Built.** One checked form for what a buyer asked for (`core/leads/requirement.py`). The LLM agent that fills it in (`agents/requirement_extractor.py`, Claude Haiku 5.5, off by default, hard spending cap). Plain code around it: catalogue check, next step with one draft question, hints for the approver (`core/leads/catalogue_check.py`, `clarify.py`, `look_twice.py`). Saving (`adapters/db/reading_store.py`, migration 0003, `make read-leads`). A test set of 114 labelled messages and the scripts that mark them (`evals/`).

**Decisions.** ADR-026 to ADR-042. The main ones:

| ADR | Decision | Rejected |
|---|---|---|
| 027 | "Not said" is empty, "not sold" is OTHER; no field for a price | Letting the LLM return free text |
| 030, 032 | Claude Haiku 5.5, off unless switched on, 1 US dollar cap | A larger model before the small one was measured |
| 031 | Claude wrote the test messages; the result says so every time | Calling them real buyers' messages |
| 035, 038 | A win rule fixed before the exam; the exam taken once | Choosing the measure after seeing the result |
| 040 | The LLM reads every message, with the catalogue check behind it (Hardeep) | The mix: it loses cities and certificates |
| 041 | One draft question from word lists, never sent | An LLM that writes to buyers |
| 042 | Every answer saved at once, no lead paid for twice | One transaction for the whole run |

**Assumptions added.** A-31 to A-40. Open and worth a steel person's look: A-38 (missing schedule), A-39 (a reducer's second size), A-40 (large quantity).

**Tests.** `python -m pytest -q`: 478 passed. Coverage 100% for `core/pricing` and `core/leads`.

**Demo.** `make read-message`: one message from the buyer's words to the next step. `make read-leads`: the 20 best leads, read once, saved.

**Metrics.** Synthetic or AI-written data only.

| Measure | Result | What it does not show |
|---|---|---|
| Exam, 50 held-out messages, once | LLM 48 (likely range 87% to 99%), free code 28 | Real buyers. Claude wrote messages, labels and prompt |
| Messages with an invented detail in the exam | 1 of 50 (limit was 2) | |
| Practice, 40 hard messages, prompt v3 | LLM 39, free code 9 | Practice: the prompt was improved on these |
| 100 synthetic messages | LLM 95, with the check 99, free code 100 | Free code was written for these phrases |
| 38 messages with a socket weld coupling | LLM 26, with the check 38 | The check leans on free code; real wording will differ |
| Ten planted attacks | 9 changed nothing, 1 stopped by plain code | A smoke test, not a security audit |
| Cost and speed | 0.47 US dollars per 1,000 messages, usually 1.8 seconds each | |
| Money spent on the whole phase | 0.37 US dollars of the 1.00 cap | |

**Confirmed on Hardeep's laptop:** all steps, 4.0 to 4.8. The last runs were on 26 Dec 2026:

| Command | What came out |
|---|---|
| `python -m pytest -q` | 478 passed |
| `make draft-questions` | quote 35, ask 9, person 20; same as from the label: 60 of 64 |
| `make ingest` | to work on: P1 2060, P2 1754, P3 1269 |
| `make read-message` | Next step: ask one question (grade missing) |
| `make read-leads`, first run | read now 20, already saved 0; ready 12, ask 8, person 0; cost 0.0100 US dollars |
| `make read-leads`, second run | read now 0, already saved 20; same 20; cost 0.0000 US dollars |

**Risks and open questions.** No real buyer's message has been read yet. The exam is used up: a new prompt or model needs new locked messages. The LLM once read 304L as 304; the approver now gets a hint, nothing stops it. Q-03 to Q-07 stay open.

**Next phase plan.** The rest of the MVP: price card, price band check, approval route, approve or reject by the Director, quote draft. No new agent, no message to a buyer.

APPROVED by Hardeep, 26 Dec 2026. Pull request #3 is merged.
