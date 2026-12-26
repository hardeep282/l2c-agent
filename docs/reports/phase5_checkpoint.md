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

**Tests.** `python -m pytest -q`: 581 passed in Claude's workspace (579 when Hardeep ran them, two were added after his review, ADR-050). Coverage 100% for `core/pricing`, `core/leads` and `core/quotes`.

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

**Confirmed on Hardeep's laptop:** steps 5.1 to 5.6, on 26 Dec 2026, in two runs with nineteen commands. Every line matched what was expected.

| Command | Result on the laptop |
|---|---|
| `python -m pytest -q` | 579 passed in 123.30 s |
| `make quotes`, twice | new 12, then same 12: a second run writes nothing |
| `make approvals` | waiting 12, Rs 57,51,870 without GST; 5 of them, Rs 40,87,750, for the Director |
| approve QD-00004/1 as Sales Manager | refused: "It needs: Director." |
| approve QD-00010/1 as Sales Manager, QD-00004/1 as Director | approved |
| change QD-00002/1 to Rs 2,000 | refused: "BLOCK: below floor: not offered" |
| change QD-00002/1 to Rs 2,260 for two things in return | version 2, Rs 1,35,600, waits for the Director, then approved |
| `document` for the three approved quotes | three pages in `out/quotes`, none for anything not approved |
| `make whole-path` | eight stages of QD-00002/2, read by claude-haiku-5-5 for 0.0005 US dollars |
| `make eval-quotes` | RESULT: PASS |

**After the review (27 Dec 2026, commit `35fd89f`), also confirmed on the laptop:** the quote page names a contact, and the card of QD-00004 shows `Also asked for: TPI, third-party inspection`. The LLM agent had read the wish correctly from "TPI required". The yes of 26 Dec 18:46 stayed valid, because only the printing changed (ADR-050).

There the real LLM had read the leads. In Claude's workspace (Python 3.12, Postgres 18, Linux), where the full-size numbers above come from, free code stood in for it. Hardeep played the Sales Manager and the Director himself: the rule about roles was tested, two different people were not.

**What the runs showed.** Three questions for the Director. Nothing was changed in the code, because it does what was agreed.

- Q-08: the buyer of QD-00002 was refused at Rs 2,000 although he is only Rs 9,400 or one order short of the rule for loyal customers. The message does not say so.
- Q-09: at the target price (11.4% below the opening price) the Sales Manager can agree without getting anything in return. Rs 6 a piece lower it takes two things in return and the Director. For Rs 360 less the company got the better deal, but the rule makes the worse one easier.
- Q-10: the buyer of QD-00004 is a key account (6 orders, Rs 89,52,220 in 12 months, synthetic). The price check uses this, the card does not show it to the person who decides.

**Risks and open questions.** No login (ADR-047). No stock, lead time or credit check. No real buyer's message, no real price list. GST not checked by a CA. Q-03 to Q-10 stay open. The quote page of QD-00002 is still to be read by Hardeep.

**Next phase plan.** To be decided with Hardeep. Candidates: real or realistic messages and a new exam, a small web page with a login for approvals, or the next part of the full plan.

AWAITING APPROVAL
