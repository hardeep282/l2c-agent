# Phase 5: quote drafts

Written by `make eval-quotes`. Plain code, no LLM call, nothing sent. **All data is synthetic (seed 42).**

## Does the lookup find the right numbers?

| Check | Result | What it does not show |
|---|---|---|
| First quotes of old deals, same material, making, packing and freight cost | 3,999 of 4,024 lines | That the costs are realistic. One generator made the tables and the quotes |
| Of the others, off by one paisa of freight | 25 of 25 lines | See the note below |
| The same lines, same floor, target and anchor | 4,023 of 4,024 lines | Anything about winning the order |
| Old first quotes that opened at the anchor | 4,024 of 4,024 lines | That the anchor is the best opening price |
| GST split on old invoices, to the paisa | 1,012 of 1,012 invoices | That the tax rule is right for real use: ask a CA |

Note on the paisa: freight such as Rs 0.945 a piece lies exactly between two paise. Our code rounds it up, in Decimal. The old quotes were made with floating-point numbers, which rounded it down. In one line this moves a price by one rupee. The rule for money (ADR-002) was not changed to hide the difference.

## Every synthetic lead that is ready

2,894 leads, read by free code. 2,894 get a price, 0 go to a person because code can't price them. Opening price, 30 days credit, costs of the day the lead arrived.

| Who has to say yes | Leads | Share |
|---|---|---|
| Sales Manager | 2,815 | 97.3% |
| Director | 73 | 2.5% |
| Director and Finance Head | 6 | 0.2% |

| Why | Leads |
|---|---|
| Sales Manager: at or above target, under Rs 5 lakh | 2,815 |
| Director: deal between Rs 5 and 25 lakh | 73 |
| Director and Finance Head: deal above Rs 25 lakh | 6 |

| On the card | Leads | Share |
|---|---|---|
| Below the minimum order of Rs 50,000 at the opening price | 1,886 | 65% |
| SCH 40 assumed | 215 | 7% |
| Schedule taken from the page the buyer clicked | 706 | 24% |
| Reducer, small end only noted | 446 | 15% |
| Warning: last deal was advance only | 181 | 6% |

The middle order is worth Rs 27,070 at the opening price. 730 drafts have more than one line. At the target price 1,970 would be below the minimum order.

What this does not show: how real buyers write, whether they accept the price, whether the goods are in stock, and how long a person needs for a card. The guardrail says ALLOW to every opening price here, because the opening price is the anchor; its refusals are tested in `tests/test_quotes_offer.py`.
