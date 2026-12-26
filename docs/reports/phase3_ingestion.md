# Phase 3 evaluation: ingestion to lead score

Written by `make eval-ingest` (rules `phase3-v1/icp_rules_v3`). All data is synthetic (seed 42): no real buyers.

| Step | Check | Result | What it does not show | |
|---|---|---|---|---|
| 3.4 | Leads through the API replay equal the source file | 5355 of 5355 | The API is our fake; the real one is untested (Q-04) | pass |
| 3.6 | Phone and city match the answer key | 100.0% and 100.0% | City spellings were listed after seeing the data (A-25) | pass |
| 3.7 | Repeat enquiries: precision and recall | 100.0% and 100.0% | The data defines a repeat the way the rule does (ADR-017) | pass |
| 3.8 | Flags on synthetic data: niche, noise, injection (recall) | 100.0%, 100.0%, 100.0% | Only 5 noise and 4 injection texts exist in the data | pass |
| 3.8 | Flags on 42 hand-written messages: noise, injection (recall) | 70.6%, 80.0% | Small set, first run, not tuned: the honest number | pass |
| 3.9 | Every stated detail read correctly by plain code | 97.8% | Patterns written after seeing the phrasing (ADR-020) | pass |
| 3.9 | Account matches that are right, with the mobile hidden | 100.0% of 6009 | Real CRMs hold typing errors; this one does not | pass |
| 3.10 | Deals won: P1, P2, P3 | 22.0%, 16.8%, 13.5% | Wins were generated using a similar score | pass |
| 3.10 | Rough order value against the quote sent (median) | 0.90 | For ranking only, never quoted (ADR-024) | pass |
| 3.11 | Leads decided and scored with reason codes | 6240 of 6240 | That a reason exists, not that a person agrees | pass |

## What happens to 6,240 enquiries

| Next action | Enquiries | Share |
|---|---|---|
| shortlist | 4,748 | 76.1% |
| person | 394 | 6.3% |
| ask_details | 335 | 5.4% |
| reject | 326 | 5.2% |
| merged | 219 | 3.5% |
| nurture | 218 | 3.5% |

Worth working on (shortlist and ask_details): 5,083, of which P1 2,060, P2 1,754, P3 1,269.

| Product category | To work on |
|---|---|
| Stainless Steel Elbow | 1,381 |
| Stainless Steel Flanges | 1,062 |
| Stainless Steel Forged Fittings | 922 |
| Stainless Steel Tee | 606 |
| Stainless Steel Reducer | 599 |
| Stainless Steel Pipe Fittings | 513 |

## One lead, start to finish

Message: "Dear Sir, we require 316L grade hex nipple DN15 70 pieces. Delivery at Patna. MTC EN 10204 3.1 required. Urgent."

- Read as: LineHint(product_type='NIP', grade='316L', size_nb_mm=15, schedule=None, quantity=70)
- Interest: strong (repeat_buyer), so shortlist
- Rough value: Rs 3,220 (for ranking only)
- Score: 74.6 = niche 25 + value 0.64 + geo 9 + buyer 15 + spec 10 + repeat 10 + urgency 5
- Priority P1, because: core_product, verified_company, complete_spec, repeat_buyer, needed_soon, small_or_unknown_value

## Known limits

- Everything here is plain code. No LLM has been used yet.
- The flag patterns miss new wording (see the hand-written test). Prices and approvals do not depend on them.
- The plain-code reader is hard to beat on this data. Phase 4 needs a tougher, hand-written test set.
- The interest gate has no answer key, so it is described, not graded.
