-- Phase 5 step 5.3: quote drafts and who decided what about them.
-- Three tables that are only ever added to. A new price is a new version, a new opinion is a new row.
-- The triggers at the end refuse UPDATE, DELETE and TRUNCATE, also when somebody tries it by hand.
-- No foreign key points to the dataset tables, because `make demo` empties and reloads those.

CREATE SEQUENCE quote_numbers;

CREATE TABLE quote_drafts (
  quote_id TEXT NOT NULL CHECK (quote_id ~ '^QD-[0-9]{5,}$'),
  version INTEGER NOT NULL CHECK (version >= 1),
  source TEXT NOT NULL,
  source_id TEXT NOT NULL,
  made_at TIMESTAMPTZ NOT NULL,
  made_by TEXT NOT NULL,
  valid_until DATE NOT NULL,
  priced_for DATE NOT NULL,
  cost_month TEXT NOT NULL,
  deliver_to TEXT NOT NULL,
  credit_days INTEGER NOT NULL CHECK (credit_days IN (0, 15, 30, 45)),
  gets TEXT[] NOT NULL,
  offer_value NUMERIC(14,2) NOT NULL CHECK (offer_value > 0),
  target_value NUMERIC(14,2) NOT NULL,
  floor_value NUMERIC(14,2) NOT NULL,
  cost_value NUMERIC(14,2) NOT NULL,
  verdict TEXT NOT NULL CHECK (verdict IN ('ALLOW', 'ALLOW_FLAG', 'ESCALATE')),
  verdict_reason TEXT NOT NULL,
  flags TEXT[] NOT NULL,
  approver TEXT NOT NULL CHECK (approver IN ('SALES_MANAGER', 'DIRECTOR', 'DIRECTOR_AND_FINANCE')),
  why_approver TEXT NOT NULL,
  notes JSONB NOT NULL,
  requirement JSONB NOT NULL,
  look_twice TEXT[] NOT NULL,
  input_key TEXT NOT NULL,
  rules_version TEXT NOT NULL,
  PRIMARY KEY (quote_id, version),
  UNIQUE (source, source_id, version),
  FOREIGN KEY (source, source_id) REFERENCES ingest_leads (source, source_id),
  CHECK (floor_value <= target_value),
  CHECK (offer_value >= floor_value OR approver <> 'SALES_MANAGER'),
  CHECK (verdict <> 'ESCALATE' OR approver <> 'SALES_MANAGER')
);

CREATE TABLE quote_draft_lines (
  quote_id TEXT NOT NULL,
  version INTEGER NOT NULL,
  line_no INTEGER NOT NULL CHECK (line_no >= 1),
  sku TEXT NOT NULL,
  name TEXT NOT NULL,
  hsn TEXT NOT NULL,
  gst_rate NUMERIC(5,2) NOT NULL,
  qty INTEGER NOT NULL CHECK (qty > 0),
  offer_price NUMERIC(14,2) NOT NULL CHECK (offer_price > 0),
  floor_price NUMERIC(14,2) NOT NULL,
  target_price NUMERIC(14,2) NOT NULL,
  anchor_price NUMERIC(14,2) NOT NULL,
  cost_to_serve NUMERIC(20,6) NOT NULL,
  tier_discount NUMERIC(5,4) NOT NULL,
  policy_id TEXT NOT NULL,
  policy_version INTEGER NOT NULL,
  PRIMARY KEY (quote_id, version, line_no),
  FOREIGN KEY (quote_id, version) REFERENCES quote_drafts (quote_id, version),
  CHECK (floor_price <= target_price AND target_price <= anchor_price)
);

CREATE TABLE quote_decisions (
  decision_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  quote_id TEXT NOT NULL,
  version INTEGER NOT NULL,
  what TEXT NOT NULL CHECK (what IN ('approve', 'reject', 'change', 'change_refused')),
  user_id TEXT NOT NULL,
  role TEXT NOT NULL CHECK (role IN ('manager', 'director', 'finance')),
  why TEXT NOT NULL CHECK (length(btrim(why)) >= 3),
  detail TEXT,
  decided_at TIMESTAMPTZ NOT NULL,
  FOREIGN KEY (quote_id, version) REFERENCES quote_drafts (quote_id, version)
);
CREATE UNIQUE INDEX one_final_answer_per_role ON quote_decisions (quote_id, version, role) WHERE what IN ('approve', 'reject');

CREATE FUNCTION quotes_only_add() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  RAISE EXCEPTION '% on % is not allowed: quote records are only added, never changed', TG_OP, TG_TABLE_NAME;
END;
$$;

CREATE TRIGGER only_add BEFORE UPDATE OR DELETE OR TRUNCATE ON quote_drafts FOR EACH STATEMENT EXECUTE FUNCTION quotes_only_add();
CREATE TRIGGER only_add BEFORE UPDATE OR DELETE OR TRUNCATE ON quote_draft_lines FOR EACH STATEMENT EXECUTE FUNCTION quotes_only_add();
CREATE TRIGGER only_add BEFORE UPDATE OR DELETE OR TRUNCATE ON quote_decisions FOR EACH STATEMENT EXECUTE FUNCTION quotes_only_add();

CREATE VIEW quote_latest AS
SELECT DISTINCT ON (quote_id) * FROM quote_drafts ORDER BY quote_id, version DESC;
