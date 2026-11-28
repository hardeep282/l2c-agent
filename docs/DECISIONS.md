

# Architecture decision records (ADRs)

Format: decision, why, alternative rejected.

## ADR-001 The graph decides what is allowed; the LLM decides how to say it
A deterministic LangGraph state machine owns stages, gates and approvals; the Deep Agent supervisor works inside stages.
Rejected: one autonomous agent controlling the whole flow (not auditable, cannot guarantee gates).

## ADR-002 Money is computed only in code
Prices, taxes, margins and payments use Python Decimal with unit and property tests; agents may only state numbers a tool returned.
Rejected: letting the LLM calculate prices (arithmetic errors, no audit trail).

## ADR-003 Build manually, step by step, with explanations
Each phase is executed by the developer with explained commands instead of an autonomous coding agent. Phases, definitions of done and checkpoint reports are unchanged.
Rejected: fully automated build (faster, but the goal is learning).

## ADR-004 Interest gate before shortlisting
Every genuine enquiry gets an instant low-cost acknowledgement asking one question; research, pricing, calls and human time go only to buyers showing interest (strong / medium / weak / none by query type, spec completeness and reply). Categories come from MCAT + extracted product.
Rejected: waiting silently for interest (loses speed-to-contact, which drives conversion).

## ADR-005 Floor price rounds UP to Rs 1
Section 3 says round half-up. For the floor only, half-up could produce a price below the true floor and violate the hard-floor principle, so the floor rounds up. Target, anchor and offers still round half-up.
Rejected: half-up everywhere (can break principle 3 by up to Rs 0.50/unit).

## ADR-006 Synthetic data generated before Phase 1
The dataset was generated during planning. In Phase 1 the generator moves to data/generators (committed); generated CSVs stay git-ignored.
Rejected: committing CSVs (large, reproducible from seed 42).

## ADR-007 Makefile with GNU Make on Windows
make demo / test / eval as the prompt specifies; GNU Make installed on Windows; CI (Linux) has make built in.
Rejected: PowerShell-only scripts (would not run in Linux CI).

## ADR-008 No langchain-community
It is archived and no longer updated; use provider-specific packages only.

## ADR-009 Pin each library in the phase that first needs it
Versions verified with pip index on 26 Sep 2026: langgraph 1.2.12, langchain 1.4.2, langchain-core 1.6.5, deepagents 0.7.19, pipecat-ai 1.12.0. Re-check at install time; exact pins recorded in requirements.txt when installed.
Rejected: installing everything now (heavier, harder to learn and debug).
## ADR-010 Line numbers as keys; no NaN in raw JSON
Pre-load test found 95 enquiries with NaN in raw_json (invalid JSON) and duplicate SKU lines in 26 quote lines and 6 order lines. Fixed in the generator: empty string for a missing company; line_no added, with keys (quote_id, version, line_no) and (order_id, line_no). No random draws changed, so all other data is identical.
Rejected: dropping duplicate lines (loses real buyer requests).

## ADR-011 Three-layer price protection and strategic escalation
Floor = max(margin floor from cost-to-serve, Director category cut-off per family x grade). Below-floor requests are never offered by the system: key, repeat (3+ orders in 12 months), high-value (Rs 10 lakh+ in 12 months) or bulk (500+ pcs) deals ESCALATE to the Director with reasons; others are BLOCKED. approval_route() applies the approval matrix from most to least senior.
Rejected: letting the AI discount below floor for loyal clients (breaks the zero-violation kill criterion).

## ADR-012 Overlapping IndiaMART pull windows
Each pull window starts 5 minutes before the previous End_Time (IndiaMART's advised strategy and prompt Section 8 "overlapping windows"), not exactly at it as the Phase 2 handoff noted. Leads seen twice are dropped on UNIQUE_QUERY_ID. Windows over 7 days are refused in code because IndiaMART would silently return only the last 7 days. Limits live in PullRules and are checked by PullGuard before every request.
Rejected: back-to-back windows (a lead stamped at the boundary or delayed on IndiaMART's side could be missed).
