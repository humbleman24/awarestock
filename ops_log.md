# AwareStock Operations Log (ops_log.md)

This log records the actual operational steps taken by agents (Gemini & Codex) to ensure transparency and prevent task duplication.

## 2026-03-18
- **[Gemini]** Initialized `AwareStock` project structure and design documents (`design_gemini.md`, `design_codex.md`).
- **[Gemini]** Defined core A-share sectors and leader stocks in `docs/data_design.md`.
- **[Gemini]** Added **Sector 3.11 Power/Green Energy** (Goldwind, NARI Tech, etc.) to `data_design.md` per user request.
- **[Gemini]** Synchronized with `data_design.md` (Codex x Gemini Aligned Version).
- **[Gemini]** Created `ops_log.md` to track implementation progress.
- **[Codex]** Upgraded `scripts/ingest_v1.py` to support `--price-adj qfq/hfq/none`, `--full-market`, and retry logic for API rate-limit/permission responses.
- **[Codex]** Fixed `sw_daily` ingestion from per-trade-date calls to range pull (`start_date/end_date`) to avoid severe throttling.
- **[Codex]** Found and fixed sample mismatch: `config/universe_v1.yaml` had 10 sectors/60 codes, missing `data_design.md` section 3.11. Added `power_green_energy` with 5 codes.
- **[Codex]** Re-ran ingestion for 5-year window (`20210319` to `20260318`) using sample-pool mode and qfq price path.
- **[Codex]** Corrected qfq consistency by rewriting `fact_stock_daily` with `daily + adj_factor` normalization (per-stock latest factor), then verified sample rows.
- **[Codex]** Backfilled `fact_sw_daily` from chunked open-day windows to overcome API single-call truncation and minute-level rate limits; table now spans 20210322~20260317.
- **[Codex]** Created reusable local skill package at `skills/awarestock-etl-runner/` with `SKILL.md`, `scripts/backfill_sw_daily.py`, and `scripts/db_report.py`.
- **[Codex]** Added stock-sector bridge model: `bridge_stock_sw` in schema and `scripts/ingest_sw_membership.py` ETL using `index_classify + index_member`.
- **[Codex]** Loaded SW taxonomy and memberships: `dim_sw_sector=511`, `bridge_stock_sw=23198`, and verified join with existing sample stock bars.
- **[Codex]** Documented design rule: bridge table can be populated before stock price tables; missing stock bars do not break the relation model.
- **[Codex]** Unified SW code standard: rebuilt `dim_sw_sector` with `SW2021 + SW2014 + fact_sw_daily补集` so all `fact_sw_daily.sw_code` are covered (`fact codes not in dim = 0`).
- **[Codex]** Added long-run text ingestion pipeline `scripts/ingest_text_v1.py` with retry/backoff, checkpoint resume (`data/text_ingest_checkpoint.json`), and phased order (stock/market first, news last).
- **[Codex]** Started background 5-year text ingestion job with logs under `data/logs/text_ingest_*.out.log` and `*.err.log`.
- **[Codex]** Extended core market data from 5 years to 10 years (`ingest_v1 --years 10 --skip-events --price-adj qfq`).
- **[Codex]** Added financial raw layer `fact_financial_raw` and new ETL `scripts/ingest_financial_10y.py`; loaded 64-stock 10-year financial datasets across available APIs.
- **[Codex]** Backfilled `fact_sw_daily` to 10-year span using chunked open-day method; current range reaches 20160322~20260318.

## 2026-03-19
- **[Codex]** Re-checked local skill workflow for FinNLP and confirmed it must be used from local git clone path `third_party/FinNLP`.
- **[Codex]** Fixed `scripts/ingest_news_compat.py` runtime bug (`name_map` scope) and switched execution to the required conda env `awarestock` (`C:\ProgramData\anaconda3\envs\awarestock\python.exe`).
- **[Codex]** Extended FinNLP provider from single-source (`yicai`) to multi-source (`yicai + eastmoney`) while keeping `--provider finnlp|tushare` compatibility for future source switch-back.
- **[Codex]** Completed full 64-stock FinNLP ingestion run (`--years 10 --rounds 1`), writing **4611** new rows in this run.
- **[Codex]** Current FinNLP text totals in DB: `fact_event_news` = **5116** rows, `distinct related_ts_code` = **64**.
- **[Codex]** Refactored news storage to provider-split tables for ingestion compatibility:
  - `fact_event_news_finnlp`
  - `fact_event_news_tushare`
  - unified read view `vw_fact_event_news_all`
- **[Codex]** Updated `scripts/ingest_news_compat.py` to write by provider table (not mixed insert into one table).
- **[Codex]** Rebuilt FinNLP news table after parser changes; current `fact_event_news_finnlp` = **5042** rows / **64** stocks.
- **[Codex]** Validation result: current FinNLP pull is dominated by Eastmoney stream posts and does not provide true 10-year historical coverage for sample stocks.
- **[Codex]** Implemented long-range FinNLP-Sina ingestion script: `scripts/ingest_finnlp_sina_date_range.py` (provider-split write to `fact_event_news_finnlp`, stock-link matching by code/name).
- **[Codex]** Verified source boundary for current Sina endpoint: earliest day with non-zero payload is **2025-05-15**; older dates return 0 in current environment.
- **[Codex]** Completed Sina range load `2025-05-15 ~ 2026-03-19`: fetched **114,234** items and wrote **98,187** new rows.
- **[Codex]** Current FinNLP table snapshot: `fact_event_news_finnlp=104,083` rows (`sina_finance_finnlp=99,041`, `eastmoney_finnlp=5,042`), date range `2025-05-15 ~ 2026-12-27`.

---
## Next Steps
1. **[Codex]** Add explicit ETL report output (table row deltas + missing reason summary) after each run.
2. **[Codex]** Add event-source fallback policy by permission tier (skip + mark unavailable in status table).
3. **[User/Codex]** Decide whether next run is sample-pool mode (64) or true full-market mode (~5000+).
