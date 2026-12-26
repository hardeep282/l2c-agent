-- Phase 4 step 4.8: what the LLM answered, and what plain code makes of it.
-- Two tables, because they age differently. An answer was paid for, so it is kept for good.
-- The next step costs nothing, so it is worked out again whenever a rule changes.

CREATE TABLE lead_readings (
  source TEXT NOT NULL,
  source_id TEXT NOT NULL,
  setup TEXT NOT NULL,
  requirement JSONB,
  problem TEXT,
  model TEXT NOT NULL,
  prompt_version TEXT,
  tokens_in INTEGER NOT NULL CHECK (tokens_in >= 0),
  tokens_out INTEGER NOT NULL CHECK (tokens_out >= 0),
  cost_usd NUMERIC(12,8) NOT NULL CHECK (cost_usd >= 0),
  seconds NUMERIC(8,3) NOT NULL CHECK (seconds >= 0),
  read_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
  PRIMARY KEY (source, source_id, setup),
  FOREIGN KEY (source, source_id) REFERENCES ingest_leads (source, source_id),
  CHECK ((requirement IS NULL) <> (problem IS NULL))
);

CREATE TABLE lead_next_steps (
  source TEXT NOT NULL,
  source_id TEXT NOT NULL,
  setup TEXT NOT NULL,
  requirement JSONB NOT NULL,
  next_step TEXT NOT NULL CHECK (next_step IN ('ready', 'ask', 'person')),
  why TEXT[] NOT NULL,
  draft_question TEXT,
  draft_language TEXT,
  look_twice TEXT[] NOT NULL,
  rules_version TEXT NOT NULL,
  decided_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
  PRIMARY KEY (source, source_id),
  FOREIGN KEY (source, source_id, setup) REFERENCES lead_readings (source, source_id, setup),
  CHECK ((draft_question IS NOT NULL) = (next_step = 'ask')),
  CHECK ((draft_language IS NOT NULL) = (next_step = 'ask')),
  CHECK ((next_step = 'ready') = (why = '{}')),
  CHECK (next_step <> 'ready' OR jsonb_array_length(requirement -> 'lines') > 0)
);

CREATE VIEW lead_worklist AS
SELECT d.priority, d.score, n.next_step, l.received_at, l.source, l.source_id, l.company, l.city, l.state, d.account_id,
       d.repeat_buyer, n.requirement, n.why, n.draft_question, n.look_twice, l.product, l.message
FROM lead_next_steps n
JOIN ingest_decisions d USING (source, source_id)
JOIN ingest_leads l USING (source, source_id)
WHERE d.action IN ('shortlist', 'ask_details')
