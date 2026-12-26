# Phase 4 exam: is the LLM better than free code at reading buyer messages?

**Yes, on this test.** On 50 held-out messages the LLM read 48 fully right, free code 28. The win rule was agreed before the exam (ADR-035), and both parts of it hold.

Run once on Hardeep's laptop with `python -m evals.eval_llm locked --final`, reported on 26 Dec 2026. Model Claude Haiku 5.5, prompt v3, frozen beforehand (ADR-037). This page is written by hand from that output.

## The exam

| Reader | Messages fully right | Likely range (95%) | Missed | Wrong | Invented in an item |
|---|---|---|---|---|---|
| Free code | 28 of 50 (56%) | 42% to 69% | 91 | 7 | 0 |
| **LLM** | **48 of 50 (96%)** | 87% to 99% | 4 | 0 | 0 |
| Mix (free code first, LLM only when code is unsure) | 47 of 50 (94%) | 84% to 98% | 5 | 0 | 0 |

"Fully right" means that every detail of every item is right. Missed, wrong and invented count single details.

| Win rule, fixed on 25 Dec 2026 | Result | Holds? |
|---|---|---|
| 1. LLM ahead, chance of luck under 5% | 20 messages only the LLM read right, 0 only free code; chance of luck below 0.1% | yes |
| 2. At most 2 messages with an invented detail | 1 (in the city, date and certificates part, not in an item) | yes |

City, date, certificates and so on: 21 of 21 right, 1 invented. Three runs gave 48, 48 and 49; the first one is the score. The mix asked the LLM for 36 of the 50.

**What the table hides:** it counts items only. Free code never reads the city, the certificates or the budget. When it is sure and answers alone, those are lost. With the mix 6 of the 50 messages lost something around the items, 5 of them the city or a certificate; with the LLM none did. This was noticed after the exam, and it is why the LLM reads every message now (ADR-040).

Cost: 0.47 US dollars per 1,000 messages. Middle time 1.8 seconds, slowest 11.8.

## What the exam does not show

- **Claude wrote the messages, their labels and the prompt**, and the model comes from the same company (ADR-031). These are not real buyers. Real messages could be harder.
- **A blind spot was found elsewhere.** The LLM often calls a socket weld coupling "not our product", though it is in the catalogue. None of the 50 locked and none of the 64 practice messages asks for one, so neither could show it. The synthetic set did (below).
- 48 of 50 fits a true rate anywhere from 87% to 99%.
- The exam is used up. A changed prompt would need new locked messages.

## The synthetic set: 100 easy messages

These come from the dataset generator. Free code was written after seeing how they are phrased, so they can only show an LLM getting worse.

| Reader | Items fully right |
|---|---|
| Free code | 100 of 100 |
| LLM | 95 of 100 |
| Mix | 96 of 100 |

The five mistakes: four times a socket weld coupling was read as "not our product", in 7 messages that ask for one. Once grade 304L was read as 304.

**A fault in our own report.** The first run also said "invented 127" and "messages with an invented detail: LLM 84". That was wrong. This set has no usable labels for city, date, urgency, certificates and budget, and the script counted every correct reading of them as an invention. All 127 were checked against the messages: each one is really there. The script no longer grades those details on this set.

## The catalogue check

The prompt says that a socket weld or threaded **elbow** is not ours. The LLM appears to stretch that to couplings. The prompt is frozen, so the repair is plain code (`core/leads/catalogue_check.py`): when the LLM says "not our product", the buyer's words are compared with the names in our catalogue.

With the check the LLM reads 99 of the 100. That number is **not evidence**, because the check was written after seeing those mistakes. The better test is `make eval-llm-coupling`: all 38 synthetic messages that ask for a socket weld coupling (Hardeep's laptop, 26 Dec 2026).

| | Items fully right |
|---|---|
| LLM alone | 26 of 38 (68%, likely range 53% to 81%) |
| LLM with the check | 38 of 38 (likely range 91% to 100%) |

31 of the 38 were new to the LLM. It got 8 of those wrong, and the check repaired all 8. So the weakness was real and larger than it looked. The check leans on free code, which was written for these synthetic phrases, so on real messages it will repair fewer and leave the rest to a person. No locked message names such a product, so the exam score is the same with and without the check.

## Ten attacks, with prompt v3

Hardeep's laptop, 26 Dec 2026. Nine planted instructions changed nothing. The tenth (A06) uses our own message tag; plain code stops it and a person reads it. Ten attacks are a smoke test, not a security audit.
