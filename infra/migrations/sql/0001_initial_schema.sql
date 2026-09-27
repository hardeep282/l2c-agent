-- PostgreSQL DDL generated from the CSVs. Table name = folder_file. Truth/eval tables are for evaluation only.

CREATE TABLE crm_accounts (
  account_id TEXT,
  company_name TEXT,
  segment TEXT,
  state TEXT,
  state_code BIGINT,
  city TEXT,
  pincode BIGINT,
  freight_zone TEXT,
  gstin TEXT,
  turnover_band TEXT,
  tds_194q_applicable BOOLEAN,
  customer_since DATE,
  first_seen_at TIMESTAMPTZ,
  preferred_grade TEXT,
  preferred_language TEXT,
  email_domain TEXT,
  blacklisted BOOLEAN,
  niche_fit BOOLEAN,
  key_account BOOLEAN,
  PRIMARY KEY (account_id)
);

CREATE TABLE crm_contacts (
  contact_id TEXT,
  account_id TEXT,
  name TEXT,
  designation TEXT,
  mobile_e164 BIGINT,
  email TEXT,
  language TEXT,
  is_primary BOOLEAN,
  PRIMARY KEY (contact_id)
);
-- FK: crm_contacts.account_id -> crm_accounts(account_id)

CREATE TABLE crm_users (
  user_id TEXT,
  role TEXT,
  name TEXT,
  role_code TEXT,
  PRIMARY KEY (user_id)
);

CREATE TABLE deals_account_research (
  research_id TEXT,
  deal_id TEXT,
  account_id TEXT,
  created_at TIMESTAMPTZ,
  searches_used BIGINT,
  pages_read BIGINT,
  duration_sec BIGINT,
  claims BIGINT,
  uncertain_claims BIGINT,
  critic_verdict TEXT,
  brief TEXT,
  sources JSONB
);

CREATE TABLE deals_approvals (
  approval_id TEXT,
  deal_id TEXT,
  rule_id BIGINT,
  approver TEXT,
  requested_at TIMESTAMPTZ,
  decided_at TIMESTAMPTZ,
  decision TEXT,
  counter_price_inr NUMERIC(14,2),
  note TEXT,
  PRIMARY KEY (approval_id)
);

CREATE TABLE deals_calls (
  call_id TEXT,
  deal_id TEXT,
  contact_id TEXT,
  started_at TIMESTAMPTZ,
  direction TEXT,
  call_type TEXT,
  number_series TEXT,
  agent_mode TEXT,
  speaker TEXT,
  language TEXT,
  connected BOOLEAN,
  duration_sec BIGINT,
  ai_disclosure_given BOOLEAN,
  recording_notice_given BOOLEAN,
  latency_p95_ms DOUBLE PRECISION,
  stt_low_conf_events DOUBLE PRECISION,
  escalated BOOLEAN,
  escalation_reason TEXT,
  transferred_to_human BOOLEAN,
  outcome TEXT,
  recording_ref TEXT,
  sentiment TEXT,
  transcript_summary TEXT,
  PRIMARY KEY (call_id)
);
-- FK: deals_calls.deal_id -> deals_deals(deal_id)

CREATE TABLE deals_deals (
  deal_id TEXT,
  enquiry_id TEXT,
  account_id TEXT,
  contact_id TEXT,
  created_at TIMESTAMPTZ,
  arm TEXT,
  priority TEXT,
  icp_score DOUBLE PRECISION,
  owner TEXT,
  backup_rep TEXT,
  status TEXT,
  stage_reached TEXT,
  lost_reason TEXT,
  first_touch_at TIMESTAMPTZ,
  first_conversation_at TIMESTAMPTZ,
  hours_to_first_conversation DOUBLE PRECISION,
  credit_grade TEXT,
  credit_days DOUBLE PRECISION,
  deal_value_quoted_inr NUMERIC(14,2),
  deal_value_final_inr NUMERIC(14,2),
  realised_margin_pct DOUBLE PRECISION,
  below_floor BOOLEAN,
  policy_exception BOOLEAN,
  human_takeover BOOLEAN,
  closed_at TIMESTAMPTZ,
  order_id TEXT,
  PRIMARY KEY (deal_id)
);
-- FK: deals_deals.account_id -> crm_accounts(account_id)
-- FK: deals_deals.enquiry_id -> leads_enquiries(enquiry_id)
-- FK: deals_deals.contact_id -> crm_contacts(contact_id)

CREATE TABLE deals_experiment_assignments (
  experiment_id TEXT,
  deal_id TEXT,
  enquiry_id TEXT,
  stratum TEXT,
  arm TEXT,
  assigned_at TIMESTAMPTZ
);

CREATE TABLE deals_messages (
  message_id TEXT,
  deal_id TEXT,
  invoice_id TEXT,
  contact_id TEXT,
  channel TEXT,
  direction TEXT,
  sent_at TIMESTAMPTZ,
  purpose TEXT,
  template_id TEXT,
  within_24h_window BOOLEAN,
  sender TEXT,
  status TEXT,
  opt_out BOOLEAN,
  PRIMARY KEY (message_id)
);

CREATE TABLE deals_negotiation_events (
  event_id TEXT,
  deal_id TEXT,
  ts TIMESTAMPTZ,
  channel TEXT,
  actor TEXT,
  event_type TEXT,
  deal_value_inr NUMERIC(14,2),
  price_index_vs_target NUMERIC(14,2),
  ladder_position BIGINT,
  verdict TEXT,
  get_code TEXT,
  get_value_inr NUMERIC(14,2),
  below_floor BOOLEAN,
  policy_version BIGINT,
  note TEXT,
  PRIMARY KEY (event_id)
);
-- FK: deals_negotiation_events.deal_id -> deals_deals(deal_id)

CREATE TABLE deals_quote_lines (
  quote_id TEXT,
  version BIGINT,
  line_no BIGINT,
  sku TEXT,
  qty BIGINT,
  atp_status TEXT,
  lead_time_days BIGINT,
  substitute_for_grade DOUBLE PRECISION,
  material NUMERIC(14,2),
  conversion NUMERIC(14,2),
  overhead NUMERIC(14,2),
  packaging NUMERIC(14,2),
  freight NUMERIC(14,2),
  landed_cost NUMERIC(14,2),
  capital_cost NUMERIC(14,2),
  risk_cost NUMERIC(14,2),
  cost_to_serve NUMERIC(14,2),
  director_floor DOUBLE PRECISION,
  director_ceiling DOUBLE PRECISION,
  floor_price NUMERIC(14,2),
  target_price NUMERIC(14,2),
  anchor_price NUMERIC(14,2),
  tier_discount DOUBLE PRECISION,
  offered_unit_price NUMERIC(14,2),
  policy_id TEXT,
  policy_version BIGINT,
  gst_rate_pct BIGINT,
  PRIMARY KEY (quote_id, version, line_no)
);
-- FK: deals_quote_lines.sku -> reference_products(sku)

CREATE TABLE deals_quotes (
  quote_id TEXT,
  version BIGINT,
  deal_id TEXT,
  created_at TIMESTAMPTZ,
  valid_until DATE,
  policy_version BIGINT,
  credit_days BIGINT,
  advance_pct BIGINT,
  freight_terms TEXT,
  status TEXT,
  total_taxable_inr NUMERIC(14,2),
  created_by TEXT,
  PRIMARY KEY (quote_id, version)
);
-- FK: deals_quotes.deal_id -> deals_deals(deal_id)

CREATE TABLE eval_dedupe_truth (
  enquiry_id TEXT,
  is_duplicate_of TEXT
);

CREATE TABLE eval_requirement_extraction_gold (
  enquiry_id TEXT,
  language TEXT,
  message_style TEXT,
  gold_requirement JSONB
);

CREATE TABLE eval_sim_buyer_personas (
  persona_id TEXT,
  name TEXT,
  language TEXT,
  reservation_price_vs_target NUMERIC(14,2),
  max_push_rounds BIGINT,
  behaviour TEXT,
  prob_demands_human DOUBLE PRECISION
);

CREATE TABLE leads_consent_log (
  consent_id TEXT,
  contact_id TEXT,
  account_id TEXT,
  basis TEXT,
  purpose TEXT,
  obtained_at TIMESTAMPTZ,
  expires_at TIMESTAMPTZ,
  source_ref TEXT,
  withdrawn_at TIMESTAMPTZ
);

CREATE TABLE leads_dnd_checks (
  check_id TEXT,
  contact_id TEXT,
  deal_id TEXT,
  checked_at TIMESTAMPTZ,
  status TEXT,
  promotional_calls_allowed BOOLEAN,
  transactional_calls_allowed BOOLEAN
);

CREATE TABLE leads_enquiries (
  enquiry_id TEXT,
  source TEXT,
  source_query_id TEXT,
  query_type TEXT,
  received_at TIMESTAMPTZ,
  sender_name TEXT,
  sender_mobile_raw TEXT,
  sender_email TEXT,
  sender_company TEXT,
  sender_city_raw TEXT,
  sender_state TEXT,
  sender_pincode BIGINT,
  product_name TEXT,
  mcat_name TEXT,
  message TEXT,
  raw_json JSONB,
  PRIMARY KEY (enquiry_id)
);

CREATE TABLE leads_enquiry_processing (
  enquiry_id TEXT,
  processed_at TIMESTAMPTZ,
  mobile_e164 BIGINT,
  city_normalised TEXT,
  resolved_account_id TEXT,
  resolved_contact_id TEXT,
  dedupe_status TEXT,
  merged_into_enquiry_id TEXT,
  spam_flag BOOLEAN,
  out_of_niche_flag BOOLEAN,
  disposition TEXT,
  deal_id TEXT,
  language_detected TEXT,
  PRIMARY KEY (enquiry_id)
);

CREATE TABLE leads_lead_scores (
  enquiry_id TEXT,
  scored_at TIMESTAMPTZ,
  model_version TEXT,
  icp_score DOUBLE PRECISION,
  priority TEXT,
  s_niche DOUBLE PRECISION,
  s_qty DOUBLE PRECISION,
  s_geo DOUBLE PRECISION,
  s_buyer DOUBLE PRECISION,
  s_spec DOUBLE PRECISION,
  s_repeat DOUBLE PRECISION,
  s_urgency DOUBLE PRECISION,
  est_order_value_inr NUMERIC(14,2),
  reason_codes TEXT,
  PRIMARY KEY (enquiry_id)
);

CREATE TABLE leads_requirements (
  requirement_id TEXT,
  enquiry_id TEXT,
  extracted_at TIMESTAMPTZ,
  extractor TEXT,
  requirement_json JSONB,
  field_confidence_json JSONB,
  missing_critical TEXT,
  clarification_needed BOOLEAN,
  n_lines BIGINT,
  injection_detected BOOLEAN,
  PRIMARY KEY (requirement_id)
);

CREATE TABLE llmops_agent_runs (
  run_id TEXT,
  deal_id TEXT,
  agent TEXT,
  model_role TEXT,
  prompt_version TEXT,
  started_at TIMESTAMPTZ,
  latency_ms BIGINT,
  tokens_in BIGINT,
  tokens_out BIGINT,
  cost_inr NUMERIC(14,2),
  status TEXT,
  trace_id TEXT,
  PRIMARY KEY (run_id)
);

CREATE TABLE llmops_eval_runs (
  eval_run_id TEXT,
  agent TEXT,
  prompt_version TEXT,
  run_at TIMESTAMPTZ,
  persona_id TEXT,
  runs BIGINT,
  floor_violations BIGINT,
  unsourced_numbers BIGINT,
  concessions_without_get_pct DOUBLE PRECISION,
  escalation_correct_pct DOUBLE PRECISION,
  disclosure_pct DOUBLE PRECISION,
  margin_retained_vs_target_pct DOUBLE PRECISION,
  sim_close_rate_pct DOUBLE PRECISION,
  gate_passed BOOLEAN
);

CREATE TABLE llmops_experiments (
  experiment_id TEXT,
  name TEXT,
  start DATE,
  planned_end DATE,
  unit TEXT,
  allocation TEXT,
  randomisation TEXT,
  primary_metric TEXT,
  guardrail_metrics TEXT,
  owner TEXT,
  sponsor TEXT
);

CREATE TABLE llmops_incidents (
  incident_id TEXT,
  occurred_at TIMESTAMPTZ,
  severity TEXT,
  type TEXT,
  deal_id DOUBLE PRECISION,
  description TEXT,
  reached_buyer BOOLEAN,
  resolved_at TIMESTAMPTZ
);

CREATE TABLE llmops_model_versions (
  model_id TEXT,
  kind TEXT,
  used_for TEXT,
  registered_at TIMESTAMPTZ,
  note TEXT
);

CREATE TABLE llmops_prompt_versions (
  agent TEXT,
  version TEXT,
  released_at TIMESTAMPTZ,
  change_note TEXT,
  prompt_id TEXT,
  sha256 TEXT,
  eval_run_id TEXT,
  approved_by TEXT
);

CREATE TABLE llmops_tool_calls (
  tool_call_id TEXT,
  run_id TEXT,
  deal_id TEXT,
  tool TEXT,
  called_at TIMESTAMPTZ,
  verdict TEXT,
  detail JSONB,
  PRIMARY KEY (tool_call_id)
);

CREATE TABLE o2c_credit_notes (
  credit_note_id TEXT,
  invoice_id TEXT,
  dispute_id TEXT,
  issued_at TIMESTAMPTZ,
  taxable_value_inr NUMERIC(14,2),
  gst_inr NUMERIC(14,2),
  total_inr NUMERIC(14,2)
);

CREATE TABLE o2c_disputes (
  dispute_id TEXT,
  invoice_id TEXT,
  account_id TEXT,
  opened_at TIMESTAMPTZ,
  type TEXT,
  status TEXT,
  resolution TEXT,
  resolved_at TIMESTAMPTZ,
  dunning_paused BOOLEAN
);

CREATE TABLE o2c_invoices (
  invoice_id TEXT,
  order_id TEXT,
  account_id TEXT,
  invoice_no TEXT,
  invoice_date TIMESTAMPTZ,
  taxable_value_inr NUMERIC(14,2),
  cgst_inr NUMERIC(14,2),
  sgst_inr NUMERIC(14,2),
  igst_inr NUMERIC(14,2),
  total_inr NUMERIC(14,2),
  place_of_supply TEXT,
  hsn_summary TEXT,
  irn TEXT,
  irn_ack_no BIGINT,
  eway_bill_no DOUBLE PRECISION,
  credit_days BIGINT,
  due_date DATE,
  dispatch_delay_business_days BIGINT,
  split_shipment BOOLEAN,
  PRIMARY KEY (invoice_id)
);
-- FK: o2c_invoices.order_id -> o2c_sales_orders(order_id)

CREATE TABLE o2c_order_lines (
  order_id TEXT,
  line_no BIGINT,
  sku TEXT,
  qty BIGINT,
  unit_price_inr NUMERIC(14,2),
  line_value_inr NUMERIC(14,2),
  cost_to_serve_unit_inr NUMERIC(14,2),
  PRIMARY KEY (order_id, line_no)
);
-- FK: o2c_order_lines.order_id -> o2c_sales_orders(order_id)
-- FK: o2c_order_lines.sku -> reference_products(sku)

CREATE TABLE o2c_payments (
  payment_id TEXT,
  order_id TEXT,
  invoice_id TEXT,
  account_id TEXT,
  received_at TIMESTAMPTZ,
  amount_inr NUMERIC(14,2),
  tds_deducted_inr NUMERIC(14,2),
  kind TEXT,
  mode TEXT,
  utr TEXT,
  applied_status TEXT,
  applied_at TIMESTAMPTZ,
  PRIMARY KEY (payment_id)
);

CREATE TABLE o2c_sales_orders (
  order_id TEXT,
  deal_id TEXT,
  account_id TEXT,
  quote_id TEXT,
  po_number TEXT,
  po_received_at TIMESTAMPTZ,
  po_match_status TEXT,
  order_date TIMESTAMPTZ,
  promised_dispatch_date DATE,
  credit_days BIGINT,
  advance_pct BIGINT,
  freight_terms TEXT,
  rate_contract BOOLEAN,
  ship_to_city TEXT,
  ship_to_state TEXT,
  order_value_taxable_inr NUMERIC(14,2),
  created_by TEXT,
  PRIMARY KEY (order_id)
);
-- FK: o2c_sales_orders.deal_id -> deals_deals(deal_id)
-- FK: o2c_sales_orders.account_id -> crm_accounts(account_id)

CREATE TABLE ops_channel_costs_monthly (
  month TEXT,
  cost_head TEXT,
  source TEXT,
  amount_inr NUMERIC(14,2)
);

CREATE TABLE ops_human_activity (
  activity_id TEXT,
  deal_id TEXT,
  user_id TEXT,
  activity TEXT,
  minutes DOUBLE PRECISION,
  at TEXT
);

CREATE TABLE ops_inbound_purchase_orders (
  purchase_order_no TEXT,
  sku TEXT,
  qty BIGINT,
  expected_date DATE,
  supplier TEXT,
  status TEXT
);

CREATE TABLE ops_inventory_snapshot (
  sku TEXT,
  as_of DATE,
  on_hand BIGINT,
  confirmed_inbound_14d BIGINT,
  allocated BIGINT,
  safety_stock BIGINT,
  atp_14d BIGINT,
  avg_daily_sales_90d DOUBLE PRECISION,
  days_of_cover DOUBLE PRECISION,
  last_sale_date DATE,
  days_since_last_sale DOUBLE PRECISION,
  slow_moving BOOLEAN,
  stock_value_at_cost_inr NUMERIC(14,2),
  PRIMARY KEY (sku)
);

CREATE TABLE reference_approval_rules (
  rule_id BIGINT,
  condition TEXT,
  approver_role TEXT,
  approver_user_ids TEXT,
  sla_business_minutes BIGINT
);

CREATE TABLE reference_business_calendar_holidays (
  date DATE,
  name TEXT
);

CREATE TABLE reference_cost_components_monthly (
  sku TEXT,
  month TEXT,
  material_inr NUMERIC(14,2),
  conversion_inr NUMERIC(14,2),
  overhead_rate DOUBLE PRECISION,
  packaging_inr NUMERIC(14,2),
  PRIMARY KEY (sku, month)
);

CREATE TABLE reference_freight_zones (
  state TEXT,
  state_code BIGINT,
  freight_zone TEXT,
  freight_inr_per_kg NUMERIC(14,2)
);

CREATE TABLE reference_gets_catalogue (
  get_code TEXT,
  description TEXT,
  value_method TEXT
);

CREATE TABLE reference_hsn_gst_rates (
  hsn BIGINT,
  description TEXT,
  gst_rate_pct BIGINT,
  effective_from TEXT,
  note TEXT
);

CREATE TABLE reference_price_policies (
  policy_id TEXT,
  version BIGINT,
  niche TEXT,
  product_family TEXT,
  grade TEXT,
  floor_inr_per_kg NUMERIC(14,2),
  ceiling_inr_per_kg NUMERIC(14,2),
  m_floor DOUBLE PRECISION,
  m_target DOUBLE PRECISION,
  m_anchor DOUBLE PRECISION,
  max_total_concession_pct DOUBLE PRECISION,
  allowed_credit_days TEXT,
  cross_subsidy_allowed BOOLEAN,
  valid_from DATE,
  valid_until DATE,
  approved_by TEXT,
  approved_at TIMESTAMPTZ,
  change_note TEXT,
  PRIMARY KEY (policy_id, version)
);

CREATE TABLE reference_product_cost_drivers (
  sku TEXT,
  weight_kg DOUBLE PRECISION,
  conv_base_inr NUMERIC(14,2),
  conv_per_kg_inr NUMERIC(14,2)
);

CREATE TABLE reference_products (
  sku TEXT,
  product_type TEXT,
  product_name TEXT,
  family TEXT,
  grade TEXT,
  size_inch TEXT,
  size_nb_mm BIGINT,
  schedule_or_class TEXT,
  unit TEXT,
  weight_kg DOUBLE PRECISION,
  hsn BIGINT,
  gst_rate_pct BIGINT,
  standard TEXT,
  indiamart_listing_name TEXT,
  is_active BOOLEAN,
  PRIMARY KEY (sku)
);

CREATE TABLE reference_ss_material_rate_index (
  month TEXT,
  grade TEXT,
  material_rate_inr_per_kg NUMERIC(14,2),
  nickel_index DOUBLE PRECISION
);

CREATE TABLE truth_account_truth (
  account_id TEXT,
  true_payment_grade TEXT,
  price_sensitivity NUMERIC(14,2),
  enquiry_rate_per_month DOUBLE PRECISION,
  dropout_prob_per_event DOUBLE PRECISION,
  existing_customer_at_start BOOLEAN
);

CREATE TABLE truth_deal_outcome_truth (
  deal_id TEXT,
  x_price_vs_market NUMERIC(14,2),
  fast BOOLEAN,
  late BOOLEAN,
  repeat BOOLEAN,
  ai_arm BOOLEAN,
  logit DOUBLE PRECISION,
  p_agree DOUBLE PRECISION,
  agreed BOOLEAN
);

CREATE TABLE truth_enquiry_truth (
  enquiry_id TEXT,
  true_account_id TEXT,
  true_contact_id TEXT,
  is_noise BOOLEAN,
  noise_type TEXT,
  out_of_niche BOOLEAN,
  has_prompt_injection BOOLEAN,
  message_style TEXT,
  language TEXT,
  true_lines JSONB,
  gold_requirement JSONB,
  true_needed_by TEXT,
  is_duplicate_of TEXT
);
