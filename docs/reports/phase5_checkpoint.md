# Phase 5 checkpoint

Phase 5 — Price, approval, quote draft (MVP form). With it the MVP is complete.

**Built.** Plain code only, no new LLM agent.

| Step | What | Files |
|---|---|---|
| 5.0 | Phase 4 confirmed, six decisions logged | `docs/` |
| 5.1 | Price of a request, with every assumption written down | `core/quotes/price.py`, `money.py`, `core/leads/places.py` (state of each city) |
| 5.2 | Opening offer, price check, who must approve | `core/quotes/offer.py`, `account.py` |
| 5.3 | Drafts saved, versions, records that can't be changed | migration 0004, `core/quotes/draft.py`, `adapters/db/quote_store.py`, `make quotes` |
| 5.4 | Approval card and the commands list, show, approve, reject, change | `core/quotes/card.py`, `apps/quotes.py`, `make approvals` |
| 5.5 | The quote page | `core/quotes/document.py` |
| 5.6 | The whole path on one screen, and the report | `apps/whole_path.py`, `evals/eval_quotes.py`, `docs/reports/phase5_quotes.md` |
| 5.7 | README, this checkpoint, demo script, study pages, handoff | `docs/DEMO.md` |

**Decisions.** ADR-043 to ADR-049.

| ADR | Decision | Rejected |
|---|---|---|
| 043 | The six decisions of Hardeep: approval rule, anchor first, dates, 30 days with a warning, small orders, no stock check | Director approves everything; small orders refused |
| 044 | Price of the lead's day, validity from the draft's day | One date for both: every old lead would have been out of date |
| 045 | A line below its floor always goes to the Director | Looking only at the total of the deal |
| 046 | Records are only added; a yes is for exactly one version and is refused if something behind it changed | One row with a status |
| 047 | Exactly the role the rule names; a name is not a login | A web page now |
| 048 | The quote page has no field for an internal number | Checking the finished text only |
| 049 | A difference of one paisa is reported | Hiding it behind a tolerance |

**Assumptions added.** A-41 to A-47. For a CA: A-44, A-45. For somebody from the steel trade: A-38, A-39, A-43.

**Tests.** `python -m pytest -q`: 579 passed in Claude's workspace. Coverage 100% for `core/pricing`, `core/leads` and `core/quotes`.

**Demo.** `docs/DEMO.md`, five minutes. `make whole-path` for one screen.

**Metrics.** Synthetic data only.

| Measure | Result | What it does not show |
|---|---|---|
| Old first quotes, same costs to the paisa | 3,999 of 4,024 lines, the other 25 off by one paisa | That the prices are realistic: one generator made both |
| The same lines, same floor, target and anchor | 4,023 of 4,024 | |
| GST split on old invoices | 1,012 of 1,012 | That it is right in law |
| Ready leads that get a price | 2,894 of 2,894 | Real wording |
| Who approves at the opening price | Sales Manager 2,815, Director 73, Director and Finance Head 6 | How long a person needs |
| Below the minimum order | 1,886 | |
| Full-size rehearsal with a stand-in for the LLM | 2,894 drafts in 19 s, second run 0 new | |

**Corrections.** The Phase 4 handoff said the old costs match exactly; 25 lines are off by one paisa (ADR-049). And it is not always true that a price below target needs two things in return: more than 12% below the opening price it goes to the Director even without them (ADR-045).

**Confirmed on Hardeep's laptop:** nothing of Phase 5 yet. Every number above comes from Claude's workspace (Python 3.12, Postgres 18, Linux), where free code stood in for the LLM's answers.

**Risks and open questions.** No login (ADR-047). No stock, lead time or credit check. No real buyer's message, no real price list. GST not checked by a CA. Q-03 to Q-07 stay open.

**Next phase plan.** To be decided with Hardeep. Candidates: real or realistic messages and a new exam, a small web page with a login for approvals, or the next part of the full plan.

AWAITING APPROVAL
