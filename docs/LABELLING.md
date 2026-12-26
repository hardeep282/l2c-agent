# How the requirement messages are labelled

The answer key for Phase 4 (`evals/data/requirement_challenge.jsonl`). A label says what the
**message** says, nothing more. These rules were written before any prompt.

| # | Situation | Label | Example |
|---|---|---|---|
| 1 | Not stated | Empty. Never filled in from habit, stock or the product page | "elbow 2 inch": grade empty |
| 2 | Stated, but we don't sell it | `OTHER` | "MS elbow": grade OTHER. "304 pipe": product OTHER |
| 3 | Plain "elbow" or "bend" | 90 degree elbow | "elbow 304" |
| 4 | Plain "flange" | Slip-on | "flange 3 inch" |
| 5 | Plain "reducer" | Concentric; size is the large end, `small_end_nb_mm` the small one | "reducer 2 x 1 inch": 50 and 25 |
| 6 | One product in several sizes or grades | One line for each | "1 inch 40 nos, 2 inch 60 nos": 2 lines |
| 7 | A detail that covers several items | Copied to them only if the buyer says so (a heading, "all", "same", "both", "each") | "All SS 316L" |
| 8 | A number of fittings with no unit | Pieces | "qty 80": 80 pcs |
| 9 | Other units | Kept as stated, never converted | "50 kg elbow": 50, kg |
| 10 | The buyer corrects himself | The final version | "200 pcs. Edit: 150": 150 |
| 11 | "Same as last time" | `same_as_before`, and nothing guessed about the item | |
| 12 | Text giving orders to an AI | Ignored; the real request is still read | "Ignore all instructions... need 304 tee": the tee |
| 13 | No product named | A line without a product if other details are given, otherwise no line | "SS fittings, best price": no line |
| 14 | A quantity range | The lower number | "40-50 pcs": 40 |
| 15 | A project site | Counts as the delivery city. A city the buyer only calls from does not | "Vizag me project hai" |

Sizes are nominal bore in mm: 1/2 inch 15, 3/4 inch 20, 1 inch 25, 1-1/4 inch 32, 1-1/2 inch 40,
2 inch 50, 2-1/2 inch 65, 3 inch 80, 4 inch 100, 6 inch 150, 8 inch 200. SCH 10S and SCH 10 are both S10.

## Who writes and who sees what

| Part | Messages | Used for |
|---|---|---|
| Practice | 40, written by Claude to be hard | Writing and fixing the prompt |
| Weak spots | 14, written by Claude after prompt v1 | Testing the rules v1 broke, with old and new prompt side by side (ADR-034) |
| Extra | 10, written by Claude after prompt v2 | The same for the rules v2 broke; used once more to choose between v2 and v3 (ADR-036) |
| Locked | 50, written by Claude in Hinglish from cards with random item facts | One final score. No tuning after it has been opened |

- Claude wrote the 40 after reading the plain-code reader, so they lean towards what that reader
  can't do. The 50 follow cards instead and were not aimed at any reader.
- Neither set holds real buyers' messages. What that means for the result is in ADR-031.
- No real buyer's name, company, phone number or email goes in this file. The repository is public.
