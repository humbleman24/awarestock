#!/usr/bin/env python3
import re
import sqlite3
from collections import Counter
from pathlib import Path


def main() -> None:
    root = Path(__file__).resolve().parents[3]
    db_path = root / "data" / "awarestock.db"
    md_path = root / "docs" / "data_design.md"

    conn = sqlite3.connect(db_path)
    try:
        tables = [
            "dim_stock",
            "dim_trade_cal",
            "fact_stock_daily",
            "fact_stock_daily_basic",
            "fact_stock_moneyflow",
            "fact_sw_daily",
            "fact_index_daily",
            "fact_index_daily_basic",
            "fact_limit_list",
            "fact_event_announcement",
            "fact_event_report",
            "fact_event_news",
            "etl_job_log",
        ]
        for t in tables:
            n = conn.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]
            print(f"{t}: {n}")

        print("fact_stock_daily range:", conn.execute("SELECT MIN(trade_date), MAX(trade_date) FROM fact_stock_daily").fetchone())
        print("fact_sw_daily range:", conn.execute("SELECT MIN(trade_date), MAX(trade_date) FROM fact_sw_daily").fetchone())
        print("fact_index_daily range:", conn.execute("SELECT MIN(trade_date), MAX(trade_date) FROM fact_index_daily").fetchone())

        idx_codes = [r[0] for r in conn.execute("SELECT DISTINCT index_code FROM fact_index_daily ORDER BY index_code")]
        print("index codes:", idx_codes)

        if md_path.exists():
            md = md_path.read_text(encoding="utf-8")
            codes = re.findall(r"`(\d{6}\.(?:SZ|SH))`", md)
            md_set = set(codes)
            cnt = Counter(codes)
            dups = sorted([(k, v) for k, v in cnt.items() if v > 1])
            stock_codes = {r[0] for r in conn.execute("SELECT DISTINCT ts_code FROM fact_stock_daily")}
            missing = sorted(md_set - stock_codes)
            print(f"data_design entries={len(codes)}, unique={len(md_set)}, duplicates={dups}")
            print(f"codes missing from fact_stock_daily={missing}")
    finally:
        conn.close()


if __name__ == "__main__":
    main()
