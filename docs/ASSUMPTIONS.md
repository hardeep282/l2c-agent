

# Assumptions

Every default taken because an input was missing (prompt Section 3), plus environment facts.
Status: OPEN = to be confirmed by the owner before real use.

| ID | Assumption | Source | Status |
|---|---|---|---|
| A-01 | Company "Demo Industries Pvt Ltd", Odisha (GSTIN state 21), turnover Rs 38 Cr so e-invoicing applies | Sec 3 default + synthetic | Synthetic |
| A-02 | Pilot niche: SS 304/304L/316/316L pipe fittings (buttweld, flanges, forged); HSN 7307xx at 18% GST | Sec 3 default | Verify GST with CA |
| A-03 | ICP: fabricators, EPC contractors, process OEMs, plant maintenance; order >= Rs 50,000; core East India (OD, WB, JH, CG, BR) | Sec 3 default | Synthetic |
| A-04 | Cost of capital 12%/yr; overhead 12% of material + conversion | Sec 3 / Sec 9 | Synthetic |
| A-05 | Margins on price: floor 12%, target 22%, anchor 30%; volume tiers 0/3/6% at 0/500/2000 pcs per line | Sec 3 + generator | Synthetic |
| A-06 | Risk rates A 0.5%, B 1%, C 1.5%, D advance only; credit days A 45, B 30, C 30, D 0; max 45 without Finance | Sec 3 | Synthetic |
| A-07 | Quote validity 7 days; re-price if cost moves > 2% | Sec 3 | Synthetic |
| A-08 | Offers round half-up to Rs 1; the FLOOR rounds UP to Rs 1 (see ADR-005) | Sec 3 + ADR-005 | Deviation logged |
| A-09 | Business hours Mon-Sat 10:00-18:30 IST; holidays 26 Jan, 15 Aug, 2 Oct only | Sec 3 | Replace with company calendar |
| A-10 | Call languages en/hi/or; Bengali speakers escalate to a human | Sec 3 | Synthetic |
| A-11 | Approval channel: web console (FastAPI) | Sec 3 default | - |
| A-12 | Telephony and WhatsApp: fake adapters first; Exotel interface first | Sec 3 default | - |
| A-13 | Models are role placeholders: reasoning-large, fast-small, voice-realtime; the small fast one is Claude Haiku 5.5 | Sec 6.2 | Part decided (ADR-030) |
| A-14 | Monthly AI + telephony budget Rs 1,50,000, alerts at 50/80/100% | Sec 3 + generator config | Synthetic |
| A-15 | Dataset is synthetic (seed 42), generated before Phase 1; IndiaMART field names match CRM API v2 | ADR-006 | - |
| A-16 | IndiaMART pull every 10-15 min, window <= 7 days, never > 5 hits/min | IndiaMART docs | - |
| A-17 | Call series 1600 for enquiry responses, 140 for promotional; consent bases as in consent_log | Assumption | OPEN - legal sign-off |
| A-18 | E-way bill threshold flat Rs 50,000 | Assumption | Verify with CA |
| A-19 | Kill-switch complaint threshold 2% of contacts | Sec 2 default | - |
| A-20 | Dev machine Windows 11, Python 3.12.3, Docker Desktop on WSL 2; CI runs on Linux | Environment | - |
| A-21 | Dataset phone numbers are random and are never dialled | Safety | - |

## Open questions

| ID | Question | Blocks |
|---|---|---|
| Q-01 | Which LLM provider(s) and API key for the build? | CLOSED: Claude Haiku 5.5, 5 US dollar cap (ADR-030) |
| Q-02 | Interest gate: current default rule, or stricter (shortlist only after a quote request)? | CLOSED: gate kept, small new buyers go to P3 (ADR-029) |
| Q-03 | LangSmith account for tracing (free tier) or an alternative? | Phase 6 |
| Q-04 | Real IndiaMART seller account available? (not blocking: fake adapter first) | Phase 3 real adapter |
| Q-05 | Telephony and WhatsApp providers for shadow mode, or stay on fakes? | Phase 8 |
| Q-06 | AWS account for deployment? | Phase 11 |
| Q-07 | Legal sign-off (TRAI, DPDP) - required before ANY real outbound contact | Go-live |
| Q-08 | Should a refusal below the floor say how close the buyer is to the rule for loyal customers (3 orders or Rs 10 lakh in 12 months)? | Real use; the Director decides |
| Q-09 | Should a discount down to the target (up to 11.4% on QD-00002) be possible without anything in return? | Real use; the Director decides |
| Q-10 | Should the approval card show the buyer's history (key account, orders and business in 12 months)? Today only the price check uses it | Real use; the Director decides |

## Assumptions added in Phase 3

| ID | Assumption | Source | Status |
|---|---|---|---|
| A-22 | Receiver number field: the replay uses RECEIVERMOBILE, the push API docs show RECEIVER_MOBILE; the lead model accepts both | IndiaMART docs, pull API name unverified | OPEN |
| A-23 | A successful pull uses the same envelope as errors (CODE 200, STATUS, MESSAGE, TOTAL_RECORDS, RESPONSE); the v2 page shows success only as an image | IndiaMART v2 help page | OPEN - confirm with a real key (Q-04) |
| A-24 | Pull API time format: IndiaMART's v2 page shows DD-Mon-YYYYHH:MM:SS in its example URL (01-Jan-202209:00:00) but DD-MM-YYYYHH:MM:SS in its text; the adapter sends the first | IndiaMART v2 help page | OPEN - confirm with a real key (Q-04) |
| A-25 | The city alias table (core/leads/places.py) was written after seeing how the generator misspells cities, so its 100% match flatters it; real data will bring unlisted spellings, which are kept and marked unknown | Step 3.6 eval | OPEN - review unknown cities on real data |
| A-26 | A 10-digit number starting 6-9 is treated as a mobile; TRAI's numbering plan also gives some 6, 7 and 8 sub-levels to landlines, so this is a shape check, not proof | TRAI 2020 numbering recommendations | ACCEPTED - numbers are never dialled (A-21) |
| A-27 | The answer keys have label errors. In Hindi and Odia messages the grade or size is written in the text but marked as not given (at least 4 of the 500 gold rows), and 43 gold rows have no message words at all, so nothing can read them | Step 3.9 audit | CLOSED in step 4.2 - 43 rows left out, 5 details corrected (ADR-028) |
| A-28 | IndiaMART query types: W direct enquiry, B and BL buy-lead, P phone call, V and BIZ catalogue view, WA WhatsApp. Website-form and referral enquiries have no type and are treated as direct | IndiaMART help pages, ADR-022 | OPEN - confirm on real leads (Q-04) |
| A-29 | The stored history score (leads_lead_scores) treats a missing company name or GSTIN as present, a bug in the generator, so its verified-company part is never below 0.8. The dataset is left unchanged; our score does not copy the bug | Step 3.10 comparison | ACCEPTED - synthetic history only |
| A-30 | Website-form and referral enquiries are read from the seeded leads_enquiries table, standing in for a form export; their product comes from the page the form was sent from | Step 3.11 | OPEN - replace with the real form feed |

## Assumptions added in Phase 4

| ID | Assumption | Source | Status |
|---|---|---|---|
| A-31 | Three more kinds of label error in the 500-row gold set: 25 rows name a product, 77 a city and 65 a date that the message never mentions. The products are removed; city and date are not graded on this set | Step 4.2 audit | ACCEPTED - errors that plain code shares could still be hidden |
| A-32 | A quantity range ("40-50 pcs") is read as its lower number, so no volume discount is given on pieces never ordered | docs/LABELLING.md rule 14 | AGREED by Hardeep, 24 Dec 2026 |
| A-33 | A socket-weld elbow is not our product (we list butt-weld elbows), so it is labelled OTHER | Message C34 | AGREED by Hardeep, 24 Dec 2026 |
| A-34 | A detail given for one item is not copied to the next unless the buyer says "same", "all", "both" or uses a heading; we ask instead | docs/LABELLING.md rule 7, message C21 | AGREED by Hardeep, 24 Dec 2026 |
| A-35 | One reading costs about 0.00043 US dollars (0.43 per 1,000 messages) and takes about 1.4 seconds | First real call, 25 Dec 2026: 3,469 tokens in, 219 out, 0.000456 US dollars, 13.7 s. The estimate before it was a third too low (2,400 tokens in). Then the practice run, 50 calls: 0.43 per 1,000 messages, middle 1.4 s, slowest 21.0 s | CONFIRMED on the laptop with prompt v1; prompts v2 and v3 cost 0.45 to 0.48 per 1,000 messages at about the same speed. The whole of steps 4.4 and 4.5 cost 0.33 US dollars up to the exam |
| A-36 | One reading per message is enough on the practice messages. The model can answer differently a second time, so one message going from wrong to right, or back, proves little | ADR-034, ADR-036 | CHECKED on the laptop: the same mark all three times on 62 to 63 of 64 messages, so one reading is nearly enough; the exam is still read three times |
| A-37 | A socket weld coupling and a half coupling are different products. Only "socket weld (full) coupling", "threaded union" and "threaded" or "hex nipple" are taken as our own names by the catalogue check | reference/products.csv, ADR-039 | OPEN - buyers may use other words; the check then leaves the item to a person |
| A-38 | A missing schedule (SCH 10 or SCH 40) is not worth a question. The quote will say which one was assumed; SCH 40 is the default, as in the rough order value (step 3.10) | ADR-041; 1,433 of the 5,083 synthetic leads have an item without one, and in 857 it is the only thing missing. On a quote the clicked page is used first; SCH 40 is then assumed for 215 of 2,894 leads, and both card and quote say so (step 5.1) | OPEN - somebody from the steel trade should confirm |
| A-39 | A reducer has two sizes, but our synthetic catalogue holds only the large one. The second size is read when stated and not asked for when missing | reference/products.csv, ADR-041 | OPEN - with a real catalogue it must be asked |
| A-40 | A quantity above 5,000 pieces on one line deserves a second look | The largest of 8,034 synthetic quote lines is 4,560 pieces; ADR-042 | OPEN - set it from real orders |

## Assumptions added in Phase 5

| ID | Assumption | Source | Status |
|---|---|---|---|
| A-41 | 30 days credit and 1% risk (credit grade B) for every buyer, because there is no credit check. Full advance costs no interest and no risk | ADR-043; prompt Section 9 | AGREED by Hardeep, 26 Dec 2026, until there is credit grading |
| A-42 | Without a delivery city the goods go to the buyer's own state. That decides freight and the kind of GST, and the quote says so | ADR-048 | OPEN - ask the buyer in real use |
| A-43 | Certificates (MTC, TPI, IBR) are named on the quote but not priced: we have no cost for them. IBR and third-party inspection usually cost extra | ADR-048 | OPEN - needs a price from the steel trade |
| A-44 | GST is worked out for each rate on the whole taxable value and rounded to the paisa. Section 170 of the CGST Act rounds tax payable to the rupee; on the synthetic invoices the paisa is kept, and so do we | ADR-048 | OPEN - verify with CA |
| A-45 | HSN 7307 at 18% GST | reference_hsn_gst_rates; public rate lists of 2026 say the same | OPEN - verify with CA |
| A-46 | "Below the minimum order" is measured on the offer without GST, not on the target price: 1,886 of 2,894 synthetic leads instead of 1,970 | ADR-043 | ACCEPTED - about two in three either way |
| A-47 | A half advance is a condition on the quote, but the price card still counts full credit cost and risk, so our margin is shown a little too low, never too high | core/quotes/draft.py | ACCEPTED for the MVP |
