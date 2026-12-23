-- Phase 3 step 3.11: where ingested leads and our decisions about them live.
-- Three ideas: keep the raw lead untouched, keep one current decision per lead,
-- and let the primary keys make a second run harmless.

CREATE TABLE ingest_runs (
  run_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  started_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
  finished_at TIMESTAMPTZ,
  rules_version TEXT NOT NULL,
  leads_read INTEGER NOT NULL DEFAULT 0,
  leads_new INTEGER NOT NULL DEFAULT 0,
  leads_refused INTEGER NOT NULL DEFAULT 0,
  decisions_new INTEGER NOT NULL DEFAULT 0,
  decisions_changed INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE ingest_leads (
  source TEXT NOT NULL,
  source_id TEXT NOT NULL,
  received_at TIMESTAMPTZ NOT NULL,
  raw JSONB NOT NULL,
  name TEXT,
  mobile TEXT CHECK (mobile ~ '^\+91[6-9][0-9]{9}$'),
  email TEXT,
  company TEXT,
  city TEXT,
  city_known BOOLEAN NOT NULL,
  state TEXT,
  pincode TEXT,
  product TEXT,
  category TEXT,
  query_type TEXT,
  message TEXT,
  script TEXT NOT NULL,
  language TEXT NOT NULL,
  first_run_id BIGINT NOT NULL REFERENCES ingest_runs (run_id),
  PRIMARY KEY (source, source_id)
);
CREATE INDEX ingest_leads_received ON ingest_leads (received_at);

CREATE TABLE ingest_refused (
  source TEXT NOT NULL,
  source_id TEXT NOT NULL,
  reason TEXT NOT NULL,
  first_run_id BIGINT NOT NULL REFERENCES ingest_runs (run_id),
  PRIMARY KEY (source, source_id)
);

CREATE TABLE ingest_decisions (
  source TEXT NOT NULL,
  source_id TEXT NOT NULL,
  duplicate_of TEXT,
  niche TEXT NOT NULL CHECK (niche IN ('core', 'adjacent', 'out', 'unknown')),
  niche_reason TEXT NOT NULL,
  noise TEXT,
  injection TEXT[] NOT NULL,
  account_id TEXT,
  contact_id TEXT,
  match_method TEXT NOT NULL,
  match_ambiguous BOOLEAN NOT NULL,
  repeat_buyer BOOLEAN NOT NULL,
  requirement JSONB NOT NULL,
  order_value_inr NUMERIC(14,2),
  interest TEXT NOT NULL CHECK (interest IN ('strong', 'medium', 'weak', 'none')),
  action TEXT NOT NULL CHECK (action IN ('shortlist', 'ask_details', 'nurture', 'reject', 'person', 'merged')),
  gate_reasons TEXT[] NOT NULL,
  score NUMERIC(4,1) NOT NULL CHECK (score BETWEEN 0 AND 100),
  priority TEXT NOT NULL CHECK (priority IN ('P1', 'P2', 'P3')),
  score_points JSONB NOT NULL,
  reason_codes TEXT[] NOT NULL,
  rules_version TEXT NOT NULL,
  decided_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
  run_id BIGINT NOT NULL REFERENCES ingest_runs (run_id),
  PRIMARY KEY (source, source_id),
  FOREIGN KEY (source, source_id) REFERENCES ingest_leads (source, source_id),
  CHECK ((duplicate_of IS NOT NULL) = (action = 'merged')),
  CHECK (action <> 'shortlist' OR (noise IS NULL AND injection = '{}'))
);

CREATE VIEW ingest_queue AS
SELECT d.priority, d.score, d.action, l.category, l.received_at, l.source, l.source_id, l.company, l.city,
       d.order_value_inr, d.repeat_buyer, d.gate_reasons, d.reason_codes, l.message
FROM ingest_decisions d
JOIN ingest_leads l USING (source, source_id)
WHERE d.action IN ('shortlist', 'ask_details', 'person')
