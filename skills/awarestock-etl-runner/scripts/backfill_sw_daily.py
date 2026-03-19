#!/usr/bin/env python3
import argparse
import datetime as dt
import sqlite3
import time
from pathlib import Path

import pandas as pd
import tushare as ts


def call_with_retry(func, retries: int = 6, base_sleep: int = 10):
    for i in range(retries):
        try:
            return func()
        except Exception as exc:
            wait = base_sleep + i * 10
            print(f"retry in {wait}s: {exc}")
            time.sleep(wait)
    raise RuntimeError("max retries exceeded")


def main() -> None:
    parser = argparse.ArgumentParser(description="Backfill fact_sw_daily by open-day chunks.")
    parser.add_argument("--years", type=int, default=5)
    parser.add_argument("--batch-open-days", type=int, default=8)
    parser.add_argument("--sleep-sec", type=float, default=0.2)
    args = parser.parse_args()

    root = Path(__file__).resolve().parents[3]
    db_path = root / "data" / "awarestock.db"

    end_date = dt.datetime.now().strftime("%Y%m%d")
    start_date = (dt.datetime.now() - dt.timedelta(days=365 * args.years)).strftime("%Y%m%d")

    token = ts.get_token()
    if not token:
        raise RuntimeError("TUSHARE_TOKEN not found.")
    ts.set_token(token)
    pro = ts.pro_api()

    cal = call_with_retry(
        lambda: pro.trade_cal(exchange="SSE", start_date=start_date, end_date=end_date, is_open="1")
    )
    trade_dates = sorted(cal["cal_date"].tolist()) if cal is not None and not cal.empty else []
    if not trade_dates:
        raise RuntimeError("No trade dates found.")

    conn = sqlite3.connect(db_path)
    total_upsert = 0
    total_chunks = (len(trade_dates) + args.batch_open_days - 1) // args.batch_open_days

    try:
        for idx in range(0, len(trade_dates), args.batch_open_days):
            s = trade_dates[idx]
            e = trade_dates[min(idx + args.batch_open_days - 1, len(trade_dates) - 1)]
            df = call_with_retry(lambda s=s, e=e: pro.sw_daily(start_date=s, end_date=e))

            if df is None or df.empty:
                continue

            df = df.rename(columns={"ts_code": "sw_code", "name": "sw_name"})
            cols = [r[1] for r in conn.execute("PRAGMA table_info(fact_sw_daily)").fetchall()]
            use_cols = [c for c in df.columns if c in cols]
            frame = df[use_cols].where(pd.notnull(df[use_cols]), None)

            sql = (
                f"INSERT OR REPLACE INTO fact_sw_daily ({','.join(use_cols)}) "
                f"VALUES ({','.join(['?' for _ in use_cols])})"
            )
            conn.executemany(sql, frame.itertuples(index=False, name=None))
            total_upsert += len(frame)

            chunk_no = idx // args.batch_open_days + 1
            if chunk_no % 20 == 0:
                conn.commit()
                print(f"progress: {chunk_no}/{total_chunks}, upsert={total_upsert}")

            time.sleep(args.sleep_sec)

        conn.commit()
        total = conn.execute("SELECT COUNT(*) FROM fact_sw_daily").fetchone()[0]
        date_range = conn.execute("SELECT MIN(trade_date), MAX(trade_date) FROM fact_sw_daily").fetchone()
        sw_codes = conn.execute("SELECT COUNT(DISTINCT sw_code) FROM fact_sw_daily").fetchone()[0]
        print(f"done: upsert={total_upsert}, total={total}, range={date_range}, sw_codes={sw_codes}")
    finally:
        conn.close()


if __name__ == "__main__":
    main()
