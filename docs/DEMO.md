# The five-minute demo

One lead, from the buyer's words to an approved quote draft. All data is synthetic, nothing is sent, and with `LLM_LIVE=0` it costs nothing.
Before you start: Docker is running, `make read-leads` and `make quotes` have run once.

| Minute | Say | Do |
|---|---|---|
| 0 | "I used to do this by hand: read an enquiry, look up a price, ask my director, write a quote." | `make approvals` |
| 1 | "The buyer wrote in Odia. One LLM agent read it. Everything after that is plain code." | `python -m apps.quotes show QD-00010` |
| 2 | "The card shows offer, target, floor, and what was assumed. It doesn't hide a guess." | Point at "SCH 40 assumed" and "stock not checked" |
| 3 | "The Sales Manager can't approve a large deal." | `python -m apps.quotes approve QD-00006/1 --as U-MGR-01 --why "Price is fine"` is refused |
| 3 | "Below the floor is refused. For a key account the same request would go to the Director." | `python -m apps.quotes change QD-00011/1 --as U-MGR-01 --why "He insists" --price 1=4000` is refused |
| 4 | "This one he may approve. Who, why and when are saved, and the database refuses to change it." | `python -m apps.quotes approve QD-00010/1 --as U-MGR-01 --why "Price is fine"` |
| 5 | "And this is the quote draft. No cost, no floor on it." | `python -m apps.quotes document QD-00010`, open the file |

To show all eight stages on one screen, with who does what: `make whole-path`.

If a draft ran out (7 days), run `make quotes`: it gets a new version, so use the number `make approvals` shows.

Questions that will come:

- *Is it real?* No. Synthetic company, synthetic leads. The process is the one I did by hand.
- *Where is the AI?* In one place: it reads the message and fills in a form. The form has no field for a price.
- *What is missing for real use?* A login, stock, a credit check, a CA's look at the tax, legal sign-off, and real messages.
