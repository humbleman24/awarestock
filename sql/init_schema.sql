PRAGMA journal_mode=WAL;

CREATE TABLE IF NOT EXISTS dim_stock (
  ts_code TEXT PRIMARY KEY,
  symbol TEXT,
  name TEXT,
  exchange TEXT,
  market TEXT,
  industry TEXT,
  list_status TEXT,
  list_date TEXT,
  delist_date TEXT,
  is_hs TEXT,
  updated_at TEXT DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS dim_trade_cal (
  exchange TEXT NOT NULL,
  cal_date TEXT NOT NULL,
  is_open TEXT NOT NULL,
  pretrade_date TEXT,
  PRIMARY KEY (exchange, cal_date)
);

CREATE TABLE IF NOT EXISTS dim_sw_sector (
  sw_code TEXT PRIMARY KEY,
  sw_name TEXT,
  level TEXT,
  parent_code TEXT,
  updated_at TEXT DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS bridge_stock_sw (
  ts_code TEXT NOT NULL,
  sw_code TEXT NOT NULL,
  sw_name TEXT,
  level TEXT,
  in_date TEXT NOT NULL,
  out_date TEXT,
  is_new TEXT,
  source TEXT DEFAULT 'index_member',
  updated_at TEXT DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (ts_code, sw_code, in_date)
);

CREATE TABLE IF NOT EXISTS fact_stock_daily (
  ts_code TEXT NOT NULL,
  trade_date TEXT NOT NULL,
  open REAL,
  high REAL,
  low REAL,
  close REAL,
  pre_close REAL,
  change REAL,
  pct_chg REAL,
  vol REAL,
  amount REAL,
  PRIMARY KEY (ts_code, trade_date)
);

CREATE TABLE IF NOT EXISTS fact_stock_daily_basic (
  ts_code TEXT NOT NULL,
  trade_date TEXT NOT NULL,
  turnover_rate REAL,
  turnover_rate_f REAL,
  volume_ratio REAL,
  pe REAL,
  pe_ttm REAL,
  pb REAL,
  ps REAL,
  ps_ttm REAL,
  dv_ratio REAL,
  dv_ttm REAL,
  total_share REAL,
  float_share REAL,
  free_share REAL,
  total_mv REAL,
  circ_mv REAL,
  PRIMARY KEY (ts_code, trade_date)
);

CREATE TABLE IF NOT EXISTS fact_stock_moneyflow (
  ts_code TEXT NOT NULL,
  trade_date TEXT NOT NULL,
  buy_sm_amount REAL,
  sell_sm_amount REAL,
  buy_md_amount REAL,
  sell_md_amount REAL,
  buy_lg_amount REAL,
  sell_lg_amount REAL,
  buy_elg_amount REAL,
  sell_elg_amount REAL,
  net_mf_amount REAL,
  PRIMARY KEY (ts_code, trade_date)
);

CREATE TABLE IF NOT EXISTS fact_event_announcement (
  event_id INTEGER PRIMARY KEY AUTOINCREMENT,
  ts_code TEXT,
  event_date TEXT,
  title TEXT,
  url TEXT,
  rec_time TEXT,
  event_type TEXT DEFAULT 'announcement'
);

CREATE TABLE IF NOT EXISTS fact_event_report (
  event_id INTEGER PRIMARY KEY AUTOINCREMENT,
  ts_code TEXT,
  event_date TEXT,
  title TEXT,
  report_type TEXT,
  inst_csname TEXT,
  author TEXT,
  url TEXT,
  event_type TEXT DEFAULT 'report'
);

CREATE TABLE IF NOT EXISTS fact_event_news (
  event_id INTEGER PRIMARY KEY AUTOINCREMENT,
  event_date TEXT,
  src TEXT,
  title TEXT,
  content TEXT,
  channels TEXT,
  related_ts_code TEXT,
  event_type TEXT DEFAULT 'news'
);

CREATE TABLE IF NOT EXISTS fact_event_news_finnlp (
  event_id INTEGER PRIMARY KEY AUTOINCREMENT,
  event_date TEXT,
  src TEXT,
  title TEXT,
  content TEXT,
  channels TEXT,
  related_ts_code TEXT,
  event_type TEXT DEFAULT 'news'
);

CREATE TABLE IF NOT EXISTS fact_event_news_tushare (
  event_id INTEGER PRIMARY KEY AUTOINCREMENT,
  event_date TEXT,
  src TEXT,
  title TEXT,
  content TEXT,
  channels TEXT,
  related_ts_code TEXT,
  event_type TEXT DEFAULT 'news'
);

CREATE TABLE IF NOT EXISTS fact_limit_list (
  ts_code TEXT NOT NULL,
  trade_date TEXT NOT NULL,
  name TEXT,
  limit_type TEXT,
  pct_chg REAL,
  turnover_ratio REAL,
  fd_amount REAL,
  open_times INTEGER,
  limit_times INTEGER,
  PRIMARY KEY (ts_code, trade_date, limit_type)
);

CREATE TABLE IF NOT EXISTS fact_event_timeline (
  timeline_id INTEGER PRIMARY KEY AUTOINCREMENT,
  ts_code TEXT NOT NULL,
  event_date TEXT NOT NULL,
  event_type TEXT NOT NULL,
  event_subtype TEXT,
  title TEXT,
  source_table TEXT,
  source_event_id TEXT,
  score_rule REAL,
  payload_json TEXT
);

CREATE TABLE IF NOT EXISTS fact_financial_raw (
  source_api TEXT NOT NULL,
  ts_code TEXT NOT NULL,
  ann_date TEXT,
  f_ann_date TEXT,
  end_date TEXT,
  report_type TEXT,
  update_flag TEXT,
  period TEXT,
  payload_json TEXT NOT NULL,
  updated_at TEXT DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (source_api, ts_code, ann_date, end_date, report_type, update_flag)
);

CREATE TABLE IF NOT EXISTS fact_sw_daily (
  sw_code TEXT NOT NULL,
  trade_date TEXT NOT NULL,
  sw_name TEXT,
  open REAL,
  high REAL,
  low REAL,
  close REAL,
  change REAL,
  pct_change REAL,
  vol REAL,
  amount REAL,
  pe REAL,
  pb REAL,
  float_mv REAL,
  total_mv REAL,
  PRIMARY KEY (sw_code, trade_date)
);

CREATE TABLE IF NOT EXISTS fact_index_daily (
  index_code TEXT NOT NULL,
  trade_date TEXT NOT NULL,
  close REAL,
  open REAL,
  high REAL,
  low REAL,
  pre_close REAL,
  change REAL,
  pct_chg REAL,
  vol REAL,
  amount REAL,
  PRIMARY KEY (index_code, trade_date)
);

CREATE TABLE IF NOT EXISTS fact_index_daily_basic (
  index_code TEXT NOT NULL,
  trade_date TEXT NOT NULL,
  turnover_rate REAL,
  turnover_rate_f REAL,
  pe REAL,
  pe_ttm REAL,
  pb REAL,
  total_mv REAL,
  float_mv REAL,
  PRIMARY KEY (index_code, trade_date)
);

CREATE TABLE IF NOT EXISTS etl_job_log (
  job_id INTEGER PRIMARY KEY AUTOINCREMENT,
  job_name TEXT NOT NULL,
  start_time TEXT NOT NULL,
  end_time TEXT,
  status TEXT NOT NULL,
  cursor_date TEXT,
  rows_written INTEGER DEFAULT 0,
  error_message TEXT
);

CREATE INDEX IF NOT EXISTS idx_stock_daily_trade_date ON fact_stock_daily(trade_date);
CREATE INDEX IF NOT EXISTS idx_stock_daily_basic_trade_date ON fact_stock_daily_basic(trade_date);
CREATE INDEX IF NOT EXISTS idx_stock_moneyflow_trade_date ON fact_stock_moneyflow(trade_date);
CREATE INDEX IF NOT EXISTS idx_bridge_stock_sw_code ON bridge_stock_sw(sw_code);
CREATE INDEX IF NOT EXISTS idx_bridge_stock_ts_code ON bridge_stock_sw(ts_code);
CREATE INDEX IF NOT EXISTS idx_bridge_stock_is_new ON bridge_stock_sw(is_new);
CREATE INDEX IF NOT EXISTS idx_event_ann_code_date ON fact_event_announcement(ts_code, event_date);
CREATE INDEX IF NOT EXISTS idx_event_report_code_date ON fact_event_report(ts_code, event_date);
CREATE INDEX IF NOT EXISTS idx_event_news_date ON fact_event_news(event_date);
CREATE INDEX IF NOT EXISTS idx_event_news_finnlp_date ON fact_event_news_finnlp(event_date);
CREATE INDEX IF NOT EXISTS idx_event_news_tushare_date ON fact_event_news_tushare(event_date);
CREATE UNIQUE INDEX IF NOT EXISTS uq_event_news_finnlp_dedup
ON fact_event_news_finnlp(event_date, src, title, COALESCE(related_ts_code, ''));
CREATE UNIQUE INDEX IF NOT EXISTS uq_event_news_tushare_dedup
ON fact_event_news_tushare(event_date, src, title, COALESCE(related_ts_code, ''));
CREATE INDEX IF NOT EXISTS idx_event_timeline_lookup ON fact_event_timeline(ts_code, event_date, event_type);
CREATE INDEX IF NOT EXISTS idx_fin_raw_source ON fact_financial_raw(source_api);
CREATE INDEX IF NOT EXISTS idx_fin_raw_ts_code ON fact_financial_raw(ts_code);
CREATE INDEX IF NOT EXISTS idx_fin_raw_end_date ON fact_financial_raw(end_date);
CREATE INDEX IF NOT EXISTS idx_sw_daily_date ON fact_sw_daily(trade_date);
CREATE INDEX IF NOT EXISTS idx_index_daily_trade_date ON fact_index_daily(trade_date);
CREATE INDEX IF NOT EXISTS idx_index_daily_date ON fact_index_daily_basic(trade_date);

CREATE VIEW IF NOT EXISTS vw_fact_event_news_all AS
SELECT event_id, event_date, src, title, content, channels, related_ts_code, event_type, 'finnlp' AS provider
FROM fact_event_news_finnlp
UNION ALL
SELECT event_id, event_date, src, title, content, channels, related_ts_code, event_type, 'tushare' AS provider
FROM fact_event_news_tushare;
