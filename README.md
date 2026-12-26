# L2C Agent: automating lead-to-cash for a B2B pipe-fittings seller

An attempt to automate the lead-to-cash process I ran by hand in B2B industrial sales:
IndiaMART enquiries come in, each one is cleaned and checked, a price is set inside the
sales director's band, the deal is negotiated, a human approves, and it ends in an invoice
and payment. Everything runs on a fully synthetic company, "Demo Industries", which sells
SS 304/316 pipe fittings.

> **Status (December 2026): the MVP is built.** One lead goes from the raw IndiaMART feed to an approved quote
> draft: cleaned, scored, read by the one LLM agent, priced by plain code, approved by a person. Nothing is ever
> sent to a buyer. The LLM agent passed its one-time exam: 48 of 50 held-out messages fully right against 28 for
> plain code. Claude wrote those messages, not real buyers ([result and limits](docs/reports/phase4_exam.md)).
> Phases 0 to 4 are confirmed on Hardeep's laptop; Phase 5 (quotes) is tested in Claude's workspace, his check is to come.

```mermaid
flowchart LR
    A[IndiaMART lead] --> B[Clean, dedupe, score]
    B --> C{{LLM agent reads the message}}
    C --> D[Plain code checks the answer]
    D -->|something missing| E[One draft question]
    D -->|unclear| F([A person])
    D -->|ready| G[Price card and price check]
    G --> H([Sales Manager or Director decides])
    H -->|yes| I[Quote draft]
```

## What works today

| Part | What it does | Evidence |
|---|---|---|
| Data platform (Phase 1) | Postgres 18 in Docker, reversible Alembic migrations, loads and verifies every dataset table | `make demo`: 51 of 51 tables loaded, row counts match |
| Pricing engine (Phase 2) | Builds a price card per quote line (floor, target, anchor) in `Decimal`, inside the director's price band | `make reconcile`: 8,034 of 8,034 historical quote lines reproduced |
| Price guardrail (Phase 2) | Every proposed offer gets `ALLOW`, `ALLOW_FLAG`, `COUNTER`, `ESCALATE` or `BLOCK`; bulk, repeat and key accounts go to the director instead of a flat block | 24 tests, including Hypothesis property tests |
| Approval rules (Phase 2) | Decides who must sign off a deal | 10 tests |
| IndiaMART ingestion (Phase 3) | Lead validation, IndiaMART's pull limits (7-day windows, 5 minutes between pulls, 365-day history), overlapping windows, a strict fake API with a replay runner, and a real adapter that is off by default | Replay: 104 windows, 5,355 of 5,355 leads accepted, 3 overlap duplicates dropped, 0 errors |
| Normalisation (Phase 3) | Phone numbers to E.164, city names to one spelling, email, PIN code, script and language detection | 6,240 enquiries: phone and city 100%, language 98.9% |
| Dedupe (Phase 3) | Links a buyer's repeat enquiries: same ID, or same buyer and product within 48 hours, unless the quantities differ | 219 of 219 repeats linked, 0 wrong (phone alone would be 41% precise) |
| Flags (Phase 3) | Marks other products, job seekers, students, sellers and prompt-injection text; labels, never deletes | Synthetic data 100%; 42 hand-written messages: 71% of noise and 80% of injections caught, no real buyer marked as noise |
| Account match and interest gate (Phase 3) | Joins a lead to a known account only when a key fits exactly one; shortlists buyers who show interest, asks the rest one question | 6,009 of 6,009 matches right with the phone number hidden |
| Lead score (Phase 3) | Seven weighted parts, P1 to P3, reason codes, and a rough order value from the pricing engine | Win rate P1 22.0%, P2 16.8%, P3 13.5%; small orders from new buyers wait in P3; rough value is 0.90 of the quote sent (median) |
| Ingest (Phase 3) | `make ingest` stores each lead once and saves one decision per lead in a single transaction | 6,240 leads; a second run changes nothing; four partial runs end exactly like one full run |
| Requirement baseline (Phase 4) | One checked shape for what a buyer asked for, a marking script that separates missed, wrong and invented details, and a repaired answer key | Plain code reads 457 of 457 repaired synthetic messages but 9 of 40 messages Claude wrote to be hard for it |
| Requirement extractor, the LLM agent (Phase 4) | Claude Haiku 5.5 fills in that shape. Off by default, hard spending cap, versioned prompt, every answer checked by plain code | Exam, taken once: 48 of 50 held-out messages fully right (likely range 87% to 99%), plain code 28; 1 message with an invented detail; about 0.47 US dollars per 1,000 messages. Claude wrote both the messages and the prompt. Known mistake: it called a socket weld coupling "not our product" in 12 of 38 synthetic messages; a plain-code catalogue check behind it repaired all 12 |
| One question (Phase 4) | Plain code decides what comes next: ready to price, ask **one** question, or give it to a person. The question is a draft in English, Hinglish or Hindi. It is never sent, and it never contains a word of the buyer's text | Drafts for all 64 practice messages in [docs/reports/phase4_questions.md](docs/reports/phase4_questions.md); 2,189 of 5,083 synthetic leads would need a question |
| Reading leads (Phase 4) | `make read-leads` lets the LLM read the best leads in the queue, saves every answer at once with its cost, and adds hints for whoever approves the price. Same model, prompt and form: never read twice | Rehearsed on the full synthetic database with a stand-in for the LLM: 20 leads read, a second run makes no call and changes nothing |
| Quote drafts (Phase 5) | Price of every item from the costs and the Director's policy of the day the lead arrived; every assumption (schedule, delivery state, credit, stock) is written on the card | All 2,894 synthetic leads that are ready get a price. Old first quotes: 3,999 of 4,024 lines the same to the paisa, 25 off by one paisa ([report](docs/reports/phase5_quotes.md)) |
| Approval (Phase 5) | One card for the person the rule names. Yes, no or another price, always with who and why. A new price is a new version and needs a new yes. The database refuses to change or delete a record | Tests for every refusal; 400 random offers per run: none below a floor passes without the Director |
| Quote page (Phase 5) | Items, GST, total, 7 days validity, assumptions, the word DRAFT. It has no field for a cost, floor or target | GST split equal on 1,012 of 1,012 synthetic invoices |

579 automated tests. Coverage is 100% for the pricing and quote code (enforced by `make test`) and
for the lead-processing code (`core/leads/`). Every Phase 3 number, next to what it does *not* show, is in
[docs/reports/phase3_ingestion.md](docs/reports/phase3_ingestion.md), written by `make eval-ingest`.

## Honest limits

- **All data is synthetic** (seed 42). No real customers, phone numbers or companies.
- **Perfect scores partly reflect the data.** The city alias list was written after seeing
  how the generator misspells cities, and the generator defines a repeat enquiry the same
  way the dedupe rules do. Past wins were drawn from a formula that uses a similar lead score.
  These numbers show the rules work as designed, not real-world accuracy.
- **Pattern rules miss new wording.** The 42 hand-written messages show it. Prices and approvals
  never depend on those patterns.
- **The real IndiaMART adapter has never run against the live API** (that needs a seller
  account). Contacting real buyers is disabled until there is legal sign-off.
- **No real buyer's message has been read yet.** The LLM agent was graded on messages written by Claude, with a prompt
  also written by Claude. It is off by default. `rag/` and `ml/` are empty placeholders.
- **Prices are right by our own tables, not by the market.** The tables and the old quotes come from the same generator.
- **There is no login.** The approval command checks what a role may do, not who is typing (ADR-047).
- **GST needs a CA** before any real use, and stock, lead time and credit are not checked: the card says so.
- **The dataset is not in this repository.** Regenerate it with the script (see below).

## Agents propose, plain code decides

One LLM agent reads the messages. Everything else built so far is deterministic, tested Python, and a person approves
every quote. In the full plan, more LLM agents do the language work (read requirements, research accounts, draft replies, negotiate),
while plain code keeps control of what is allowed: the price guardrail, the approval rules,
and a human sign-off before anything is committed.

## How this differs from IndiaMART's own AI

IndiaMART's Lead Manager already ranks leads by buyer intent and suggests replies, and
IndiaMART has described its next step: an agent that replies for the seller, learning from
the seller's past conversations, with each seller choosing how much it may send without
review ([CIO.com, Nov 2026](https://www.cio.com/article/4243169/from-search-to-decision-how-indiamart-is-scaling-agentic-ai-for-b2b-commerce.html)).
It also runs IM VANI, a voice AI for buyer calls
([Indian Television, 2026](https://indiantelevision.com/mam/indiamart-deploys-indias-largest-agentic-ai-commerce-system-with-squadstack-ai)).

This project sits on the seller's side of that line. It knows the seller's own cost model,
price band and approval rules, and it is designed to carry a deal past the quote into
order, invoice and payment. The two could work together rather than compete.

## The slimmer MVP

One end-to-end path with a single LLM agent:

IndiaMART lead → normalise and dedupe (built) → interest gate and lead score (built) →
**requirement extraction, the only LLM agent (built)** → one draft question if something is missing (built) →
price card and guardrail (built) → a person approves (built) → quote draft (built).

The agent had a baseline to beat. A plain-code reader already handles the synthetic enquiries, so
the LLM was judged on 50 held-out messages its prompt was never tuned on, and won 48 to 28. Claude wrote
them, not real buyers, which limits what the win proves (ADR-031). Exam:
[docs/reports/phase4_exam.md](docs/reports/phase4_exam.md). Baseline and label
errors: [docs/reports/phase4_baseline.md](docs/reports/phase4_baseline.md).

Left out of the MVP: voice, account research, the LangGraph supervisor, and invoicing and
payments. Those stay in the full plan below.

## Planned (not built)

| Phase | Plan |
|---|---|
| 4 | Buyer reorder and credit models (the LLM agent of this phase is built) |
| 5 | Account research, product search (RAG), pitch drafting with cited sources (our own Phase 5 was the rest of the MVP) |
| 6 | LangGraph state machine with a supervisor over the agents |
| 7 | Chat negotiation with a critic, and a web page with a login for approvals |
| 8 | Voice pipeline, fake telephony first |
| 9 | Quote, order, GST invoice, dunning, cash matching |
| 10-11 | Cost optimiser, dashboards, security review, deployment |

## Run it (Windows PowerShell)

Needs Python 3.12, Docker Desktop and GNU Make.

```powershell
git clone https://github.com/hardeep282/l2c-agent.git
cd l2c-agent
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env          # then put your own Postgres password in .env

$env:L2C_OUT = "data/l2c_dataset"
python data/generators/generate_l2c_dataset.py   # synthetic dataset, seed 42

python -m pytest -q                  # all tests
make demo                            # Postgres in Docker, load and verify 51 tables
make reconcile                       # re-price the historical quote lines
python -m adapters.indiamart.replay  # replay two years of IndiaMART leads
make ingest                          # leads in, decisions and work queue out
make eval-ingest                     # grade every Phase 3 step, write the report
make eval-extract                    # grade how well buyer messages are read (no LLM yet)
make read-message                    # follow one message to the next step; free while the LLM is off
                                     # line by line in VS Code: docs/DEBUGGING.md
make eval-llm                        # compare plain code, LLM and mix; needs a key, about 3 cents
make eval-llm-weak                   # old prompt against new on 14 weak-spot messages, about 2 cents
make choose-prompt                   # the last two prompts, 64 messages three times each, about 16 cents
make eval-llm-gold                   # 100 easy synthetic messages, about 5 cents
make eval-llm-coupling               # one product the LLM often gets wrong, 38 messages, about 2 cents
make draft-questions                 # the question L2C would ask for each practice message, free, never sent
make read-leads                      # the LLM reads the 20 best leads once and saves the next step, about 1 cent
make quotes                          # a quote draft for every ready lead
make approvals                       # what waits for whom
python -m apps.quotes show QD-00001  # the approval card
python -m apps.quotes approve QD-00001/1 --as U-MGR-01 --why "Price is fine"
python -m apps.quotes document QD-00001   # the quote page, written to out/quotes
make whole-path                      # one lead from the buyer's words to the quote page
make eval-quotes                     # check prices against old quotes and invoices, write the report
```

## Repository layout

| Folder | Contents |
|---|---|
| `core/pricing/` | Pricing engine, guardrail, approval rules |
| `core/leads/` | Normalise, dedupe, flags, spec reader, account match, interest gate, order value, score, pipeline; the requirement form, readers, catalogue check, next step and hints |
| `core/quotes/` | Price of a request with its assumptions, offer and approver, draft, approval card, quote page |
| `core/clock.py` | A clock that tests can control |
| `adapters/indiamart/` | Lead model, pull rules, fake API, replay runner, real adapter (off) |
| `adapters/db/` | Saves leads, decisions, LLM readings, next steps, quote drafts and decisions in Postgres |
| `agents/` | The one LLM agent (requirement extractor) and its fake |
| `prompts/` | Versioned prompts |
| `adapters/llm/` | LLM provider (off), prices and the spending cap |
| `apps/` | The commands: ingest, read messages, quotes and approvals, the whole path |
| `evals/` | Scripts that grade results against the dataset's answer keys |
| `tests/` | Unit and property tests |
| `infra/` | Docker Compose and Alembic migrations |
| `data/` | Dataset generator and loader (the dataset itself is not committed) |
| `docs/` | `DECISIONS.md` (design decisions), `ASSUMPTIONS.md` (assumptions and open questions), `DEBUGGING.md` (watch the code run in VS Code), `DEMO.md` (a five-minute demo) |

## Key decisions

- Buyers are only shortlisted once they show purchase interest (ADR-004).
- Never reject on price alone: bulk, repeat and key accounts go to the director (ADR-011).
- IndiaMART pulls overlap by 5 minutes, and the lead ID makes re-pulls harmless (ADR-012).
- The real IndiaMART adapter is off unless deliberately switched on (ADR-015).
- Dedupe puts precision first: a wrong link could hide a real order (ADR-017).
- Injection detection is an alarm; the defence is that no message can reach prices or approvals (ADR-019).
- The LLM must beat a plain-code baseline to earn its cost (ADR-020).
- A line below its floor always goes to the Director, even in a good deal (ADR-045).
- Quote records are only added, and a yes is for exactly one version (ADR-046).

Full list: [docs/DECISIONS.md](docs/DECISIONS.md).

---

Built by Hardeep Bamrah as a portfolio project, with Claude as a coding assistant. Steps up to
3.7 were built and run step by step on Hardeep's laptop. Steps 3.8 to 3.12, Phase 4 and Phase 5 are written and
tested by Claude at Hardeep's direction (Python 3.12, Postgres 18, Linux).
