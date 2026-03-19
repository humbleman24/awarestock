---
name: awarestock-etl-runner
description: Run and maintain AwareStock ETL end-to-end (init DB, ingest 5y qfq data, backfill sw_daily, validate row counts/ranges, and diagnose Tushare permission/rate-limit gaps).
---

# AwareStock ETL Runner

Use this skill when the user asks to:
- initialize or re-run AwareStock data ingestion
- fill missing market data (stocks, indexes, sectors)
- verify whether data is complete
- explain why specific tables are empty

## Preconditions

- Project root: `D:\humbleman\Fin_Self\AwareStock`
- Python env: `C:\ProgramData\anaconda3\envs\awarestock\python.exe`
- `TUSHARE_TOKEN` available via env var or local tushare token config

## Default workflow (production-safe)

1. Initialize database schema:
```powershell
& 'C:\ProgramData\anaconda3\envs\awarestock\python.exe' scripts/init_db.py
```

2. Ingest stock/index/core data for sample pool, 5 years, qfq:
```powershell
& 'C:\ProgramData\anaconda3\envs\awarestock\python.exe' scripts/ingest_v1.py --years 5 --pause-sec 0.12 --price-adj qfq
```

3. Backfill `fact_sw_daily` in chunks to avoid truncation/rate-limit issues:
```powershell
& 'C:\ProgramData\anaconda3\envs\awarestock\python.exe' skills/awarestock-etl-runner/scripts/backfill_sw_daily.py --years 5 --batch-open-days 8
```

4. Build stock-sector bridge (`bridge_stock_sw`) and refresh `dim_sw_sector`:
```powershell
& 'C:\ProgramData\anaconda3\envs\awarestock\python.exe' scripts/ingest_sw_membership.py --src SW2021 --pause-sec 0.15
```

5. Print final ETL report:
```powershell
& 'C:\ProgramData\anaconda3\envs\awarestock\python.exe' skills/awarestock-etl-runner/scripts/db_report.py
```

6. Ingest text/event data with retry + checkpoint (5y):
```powershell
& 'C:\ProgramData\anaconda3\envs\awarestock\python.exe' scripts/ingest_text_v1.py --years 5 --pause-sec 0.4 --max-retries 8 --base-sleep 8
```

## Full-market mode (optional)

Run only when user explicitly asks for all stocks:
```powershell
& 'C:\ProgramData\anaconda3\envs\awarestock\python.exe' scripts/ingest_v1.py --full-market --years 5 --pause-sec 0.12 --skip-events --price-adj qfq --stock-status L,P,D
```

## Expected table targets

- Stock sample pool tables should be populated:
  - `dim_stock`
  - `fact_stock_daily` (qfq)
  - `fact_stock_daily_basic`
  - `fact_stock_moneyflow`
- Index tables should include 5 indices:
  - `fact_index_daily`
  - `fact_index_daily_basic`
- Sector trend table:
  - `fact_sw_daily` (should be multi-year after backfill script)
- Stock-sector relation:
  - `bridge_stock_sw` (can exist even when some stocks have not ingested daily bars yet)

## Known non-fatal gaps

`anns_d`, `research_report`, `news`, `limit_list_d` may be empty or partial due to user token permission/frequency tier.  
If blocked, do not fail the whole ETL; report the blocked sources explicitly.

## Recovery rules

- If a run is interrupted, rerun the same command; writes are idempotent due to `INSERT OR REPLACE`.
- If `fact_sw_daily` shows only recent days, run `backfill_sw_daily.py`.
- If qfq mismatch is suspected, rerun stock daily via `--price-adj qfq` and compare sampled rows to Tushare API.
