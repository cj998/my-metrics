-- telco.db 설계: 12개 테이블 · 기본 키 · 외래 키 11개 · CHECK · 인덱스.
-- 날짜는 TEXT('YYYY-MM-DD'), 불리언은 INTEGER 0/1, 빈 칸은 NULL 허용 컬럼 5개만 NULL.
-- 외래 키 검사(PRAGMA foreign_keys)는 연결마다 켜야 동작한다.

CREATE TABLE campaigns (
  campaign_id         TEXT PRIMARY KEY,
  campaign_name       TEXT NOT NULL,
  acquisition_channel TEXT NOT NULL,
  objective           TEXT NOT NULL,
  start_date          TEXT NOT NULL CHECK (date(start_date) IS start_date),
  end_date            TEXT NOT NULL CHECK (date(end_date) IS end_date),
  target_segment      TEXT NOT NULL,
  total_budget        INTEGER NOT NULL CHECK (total_budget > 0),
  CHECK (end_date >= start_date)
);

CREATE TABLE agents (
  agent_id         TEXT PRIMARY KEY,
  team             TEXT NOT NULL,
  hire_date        TEXT NOT NULL CHECK (date(hire_date) IS hire_date),
  job_satisfaction REAL NOT NULL,
  burnout_score    REAL NOT NULL,
  training_hours   REAL NOT NULL,
  is_resigned      INTEGER NOT NULL CHECK (is_resigned IN (0, 1))
);

CREATE TABLE experiments (
  experiment_id      TEXT PRIMARY KEY,
  experiment_name    TEXT NOT NULL,
  hypothesis         TEXT NOT NULL,
  target_funnel_step TEXT NOT NULL,
  primary_metric     TEXT NOT NULL,
  guardrail_metric   TEXT NOT NULL,
  start_date         TEXT NOT NULL CHECK (date(start_date) IS start_date),
  end_date           TEXT NOT NULL CHECK (date(end_date) IS end_date),
  CHECK (end_date >= start_date)
);

CREATE TABLE customers (
  customer_id         TEXT PRIMARY KEY,
  customer_name       TEXT NOT NULL,
  visitor_id          TEXT,
  signup_date         TEXT NOT NULL CHECK (date(signup_date) IS signup_date),
  acquisition_channel TEXT NOT NULL,
  campaign_id         TEXT REFERENCES campaigns (campaign_id),
  plan_type           TEXT NOT NULL,
  monthly_fee         INTEGER NOT NULL CHECK (monthly_fee > 0),
  age_group           TEXT NOT NULL,
  region              TEXT NOT NULL,
  device_os           TEXT NOT NULL,
  is_churned          INTEGER NOT NULL CHECK (is_churned IN (0, 1)),
  churn_date          TEXT CHECK (date(churn_date) IS churn_date),
  CHECK ((is_churned = 1) = (churn_date IS NOT NULL)),
  CHECK (churn_date IS NULL OR churn_date >= signup_date)
);

CREATE TABLE sessions (
  session_id          TEXT PRIMARY KEY,
  visitor_id          TEXT NOT NULL,
  session_date        TEXT NOT NULL CHECK (date(session_date) IS session_date),
  acquisition_channel TEXT NOT NULL,
  campaign_id         TEXT REFERENCES campaigns (campaign_id),
  device              TEXT NOT NULL,
  is_first_visit      INTEGER NOT NULL CHECK (is_first_visit IN (0, 1)),
  duration_sec        INTEGER NOT NULL
);

CREATE TABLE funnel_events (
  event_id        TEXT PRIMARY KEY,
  visitor_id      TEXT NOT NULL,
  session_id      TEXT NOT NULL REFERENCES sessions (session_id),
  event_timestamp TEXT NOT NULL CHECK (datetime(event_timestamp) IS event_timestamp),
  event_date      TEXT NOT NULL CHECK (date(event_date) IS event_date),
  funnel_step     TEXT NOT NULL,
  step_order      INTEGER NOT NULL
);

CREATE TABLE experiment_assignments (
  experiment_id TEXT NOT NULL REFERENCES experiments (experiment_id),
  visitor_id    TEXT NOT NULL,
  variant       TEXT NOT NULL,
  assigned_at   TEXT NOT NULL CHECK (date(assigned_at) IS assigned_at),
  PRIMARY KEY (experiment_id, visitor_id)
) WITHOUT ROWID;

CREATE TABLE ad_spend (
  campaign_id TEXT NOT NULL REFERENCES campaigns (campaign_id),
  spend_date  TEXT NOT NULL CHECK (date(spend_date) IS spend_date),
  impressions INTEGER NOT NULL,
  clicks      INTEGER NOT NULL,
  spend       INTEGER NOT NULL CHECK (spend > 0),
  PRIMARY KEY (campaign_id, spend_date),
  CHECK (clicks <= impressions)
) WITHOUT ROWID;

CREATE TABLE support_tickets (
  ticket_id        TEXT PRIMARY KEY,
  customer_id      TEXT NOT NULL REFERENCES customers (customer_id),
  agent_id         TEXT NOT NULL REFERENCES agents (agent_id),
  created_date     TEXT NOT NULL CHECK (date(created_date) IS created_date),
  contact_channel  TEXT NOT NULL,
  ticket_category  TEXT NOT NULL,
  duration_min     INTEGER NOT NULL,
  resolution_hours REAL NOT NULL,
  status           TEXT NOT NULL,
  is_recontact     INTEGER NOT NULL CHECK (is_recontact IN (0, 1))
);

CREATE TABLE csat_survey (
  survey_id   TEXT PRIMARY KEY,
  ticket_id   TEXT NOT NULL UNIQUE REFERENCES support_tickets (ticket_id),
  customer_id TEXT NOT NULL REFERENCES customers (customer_id),
  survey_date TEXT NOT NULL CHECK (date(survey_date) IS survey_date),
  csat        INTEGER NOT NULL CHECK (csat BETWEEN 1 AND 5),
  nps         INTEGER NOT NULL CHECK (nps BETWEEN 0 AND 10),
  comment     TEXT
);

CREATE TABLE usage_monthly (
  customer_id     TEXT NOT NULL REFERENCES customers (customer_id),
  year_month      TEXT NOT NULL CHECK (date(year_month || '-01') IS year_month || '-01'),
  data_gb         REAL NOT NULL,
  voice_min       INTEGER NOT NULL,
  sms_count       INTEGER NOT NULL,
  billing_amount  INTEGER NOT NULL CHECK (billing_amount > 0),
  app_login_count INTEGER NOT NULL,
  service_count   INTEGER NOT NULL,
  is_active       INTEGER NOT NULL CHECK (is_active IN (0, 1)),
  PRIMARY KEY (customer_id, year_month)
) WITHOUT ROWID;

CREATE TABLE voc (
  voc_id          TEXT PRIMARY KEY,
  customer_id     TEXT NOT NULL REFERENCES customers (customer_id),
  received_date   TEXT NOT NULL CHECK (date(received_date) IS received_date),
  contact_channel TEXT NOT NULL,
  voc_type        TEXT NOT NULL,
  voc_category    TEXT NOT NULL,
  content         TEXT NOT NULL,
  sentiment       TEXT NOT NULL
);

-- ===== INDEXES (데이터를 넣은 뒤에 만든다. build_telco_db.py 가 이 줄을 기준으로 나눈다) =====
CREATE UNIQUE INDEX ux_customers_visitor ON customers (visitor_id) WHERE visitor_id IS NOT NULL;
CREATE INDEX ix_customers_campaign   ON customers (campaign_id);
CREATE INDEX ix_sessions_visitor     ON sessions (visitor_id);
CREATE INDEX ix_sessions_campaign    ON sessions (campaign_id);
CREATE INDEX ix_funnel_session       ON funnel_events (session_id);
CREATE INDEX ix_funnel_visitor       ON funnel_events (visitor_id);
CREATE INDEX ix_assign_visitor       ON experiment_assignments (visitor_id);
CREATE INDEX ix_tickets_customer     ON support_tickets (customer_id);
CREATE INDEX ix_tickets_agent        ON support_tickets (agent_id);
CREATE INDEX ix_csat_customer        ON csat_survey (customer_id);
CREATE INDEX ix_voc_customer         ON voc (customer_id);
