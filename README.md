# L2C Agent: automating lead-to-cash for a B2B pipe-fittings seller

An attempt to automate the lead-to-cash process I ran by hand in B2B industrial sales:
IndiaMART enquiries come in, each one is cleaned and checked, a price is set inside the
sales director's band, the deal is negotiated, a human approves, and it ends in an invoice
and payment. Everything runs on a fully synthetic company, "Demo Industries", which sells
SS 304/316 pipe fittings.

> **Status (December 2026): paused after Phase 3, step 3.7.**
> The foundations below are built and tested. **No LLM agent has been built yet**: the
> first one (reading requirements out of enquiries) was planned for Phase 4. A slimmer
> MVP is next (see [Next: a slimmer MVP](#next-a-slimmer-mvp)).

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

156 automated tests. Coverage is 100% for the pricing code (enforced by `make test`) and
for each Phase 3 module.

## Honest limits

- **All data is synthetic** (seed 42). No real customers, phone numbers or companies.
- **Perfect scores partly reflect the data.** The city alias list was written after seeing
  how the generator misspells cities, and the generator defines a repeat enquiry the same
  way the dedupe rules do. These numbers show the rules work as designed, not real-world accuracy.
- **The real IndiaMART adapter has never run against the live API** (that needs a seller
  account). Contacting real buyers is disabled until there is legal sign-off.
- **No LLM or agent code yet.** `agents/`, `rag/`, `ml/`, `prompts/` and `apps/` are empty
  placeholders for later phases.
- **The dataset is not in this repository.** Regenerate it with the script (see below).

## Agents propose, plain code decides

Everything built so far is deterministic, tested Python. In the planned design, LLM agents
do the language work (read requirements, research accounts, draft replies, negotiate),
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

## Next: a slimmer MVP

One end-to-end path with a single LLM agent:

IndiaMART lead → normalise and dedupe (built) → interest gate and ICP score → **requirement
extraction (the only LLM agent)** → pricing engine and guardrail (built) → director
approval → quote draft.

Left out of the MVP: voice, account research, the LangGraph supervisor, and invoicing and
payments. Those stay in the full plan below.

## Planned (not built)

| Phase | Plan |
|---|---|
| 3 (rest) | Spam and out-of-niche flags, prompt-injection detection, interest gate, ICP score, database load |
| 4 | First LLM agent: requirement extraction; buyer reorder and credit models |
| 5 | Account research, product search (RAG), pitch drafting with cited sources |
| 6 | LangGraph state machine with a supervisor over the agents |
| 7 | Chat negotiation with a critic, and a human approval console |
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
python -m evals.eval_normalise       # grade normalisation
python -m evals.eval_dedupe          # grade dedupe
```

## Repository layout

| Folder | Contents |
|---|---|
| `core/pricing/` | Pricing engine, guardrail, approval rules |
| `core/leads/` | Normalisation and dedupe |
| `core/clock.py` | A clock that tests can control |
| `adapters/indiamart/` | Lead model, pull rules, fake API, replay runner, real adapter (off) |
| `evals/` | Scripts that grade results against the dataset's answer keys |
| `tests/` | Unit and property tests |
| `infra/` | Docker Compose and Alembic migrations |
| `data/` | Dataset generator and loader (the dataset itself is not committed) |
| `docs/` | `DECISIONS.md` (design decisions) and `ASSUMPTIONS.md` (assumptions and open questions) |

## Key decisions

- Buyers are only shortlisted once they show purchase interest (ADR-004).
- Never reject on price alone: bulk, repeat and key accounts go to the director (ADR-011).
- IndiaMART pulls overlap by 5 minutes, and the lead ID makes re-pulls harmless (ADR-012).
- The real IndiaMART adapter is off unless deliberately switched on (ADR-015).
- Dedupe puts precision first: a wrong link could hide a real order (ADR-017).

Full list: [docs/DECISIONS.md](docs/DECISIONS.md).

---

Built by Hardeep Bamrah as a portfolio project, with Claude as a coding assistant. Every
step was run and checked locally.
