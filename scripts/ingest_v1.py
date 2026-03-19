#!/usr/bin/env python3
import argparse
import datetime as dt
import os
import sqlite3
import time
from pathlib import Path
from typing import Dict, Iterable, List

import pandas as pd
import tushare as ts
import yaml

ROOT = Path(__file__).resolve().parents[1]
DB_FILE = ROOT / "data" / "awarestock.db"
UNIVERSE_FILE = ROOT / "config" / "universe_v1.yaml"


def ymd(days_ago: int = 0) -> str:
    return (dt.datetime.now() - dt.timedelta(days=days_ago)).strftime("%Y%m%d")


def load_universe() -> Dict[str, List[str]]:
    data = yaml.safe_load(UNIVERSE_FILE.read_text(encoding="utf-8"))
    sectors = data.get("sectors", {})
    indexes = data.get("indexes", [])
    codes = sorted({c for items in sectors.values() for c in items})
    return {"stocks": codes, "indexes": indexes}


def parse_statuses(text: str) -> List[str]:
    parts = [x.strip().upper() for x in text.split(",") if x.strip()]
    return parts or ["L"]


def get_pro_client():
    token = os.getenv("TUSHARE_TOKEN") or ts.get_token()
    if not token:
        raise RuntimeError("TUSHARE_TOKEN not found.")
    return ts.pro_api(token)


def call_with_retry(func, retries: int = 5, sleep_sec: float = 5.0):
    for i in range(retries):
        try:
            return func()
        except Exception as exc:
            msg = str(exc)
            if "每分钟" in msg or "最多访问" in msg or "抱歉" in msg:
                wait = sleep_sec * (i + 1)
                print(f"rate/permission hit, retry in {wait:.1f}s: {msg}")
                time.sleep(wait)
                continue
            raise
    raise RuntimeError("max retries exceeded for Tushare call")


def table_cols(conn: sqlite3.Connection, table: str) -> List[str]:
    rows = conn.execute(f"PRAGMA table_info({table})").fetchall()
    return [r[1] for r in rows]


def upsert_df(conn: sqlite3.Connection, table: str, df: pd.DataFrame) -> int:
    if df is None or df.empty:
        return 0
    cols = table_cols(conn, table)
    use_cols = [c for c in df.columns if c in cols]
    if not use_cols:
        return 0
    frame = df[use_cols].copy()
    frame = frame.where(pd.notnull(frame), None)

    placeholders = ",".join(["?" for _ in use_cols])
    col_sql = ",".join(use_cols)
    sql = f"INSERT OR REPLACE INTO {table} ({col_sql}) VALUES ({placeholders})"
    conn.executemany(sql, frame.itertuples(index=False, name=None))
    return len(frame)


def ingest_trade_cal(pro, conn: sqlite3.Connection, start_date: str, end_date: str) -> int:
    df = pro.trade_cal(exchange="SSE", start_date=start_date, end_date=end_date)
    return upsert_df(conn, "dim_trade_cal", df)


def get_stock_basic_df(pro, statuses: List[str]) -> pd.DataFrame:
    frames = []
    for s in statuses:
        df = call_with_retry(
            lambda s=s: pro.stock_basic(
                exchange="",
                list_status=s,
                fields="ts_code,symbol,name,exchange,market,industry,list_status,list_date,delist_date,is_hs",
            )
        )
        if df is not None and not df.empty:
            frames.append(df)
    if not frames:
        return pd.DataFrame()
    out = pd.concat(frames, ignore_index=True).drop_duplicates(subset=["ts_code"])
    return out


def ingest_stock_basic(pro, conn: sqlite3.Connection, stock_basic_df: pd.DataFrame, universe_codes: Iterable[str] | None = None) -> int:
    if universe_codes is not None:
        df = stock_basic_df[stock_basic_df["ts_code"].isin(set(universe_codes))].copy()
    else:
        df = stock_basic_df.copy()
    return upsert_df(conn, "dim_stock", df)


def ingest_stock_series(
    pro,
    conn: sqlite3.Connection,
    ts_code: str,
    start_date: str,
    end_date: str,
    pause_sec: float,
    price_adj: str,
) -> Dict[str, int]:
    counts = {"daily": 0, "daily_basic": 0, "moneyflow": 0}

    if price_adj == "none":
        daily = call_with_retry(lambda: pro.daily(ts_code=ts_code, start_date=start_date, end_date=end_date))
    else:
        daily = call_with_retry(lambda: ts.pro_bar(ts_code=ts_code, adj=price_adj, start_date=start_date, end_date=end_date))
        if daily is None:
            daily = pd.DataFrame()
    counts["daily"] = upsert_df(conn, "fact_stock_daily", daily)
    time.sleep(pause_sec)

    daily_basic = call_with_retry(lambda: pro.daily_basic(ts_code=ts_code, start_date=start_date, end_date=end_date))
    counts["daily_basic"] = upsert_df(conn, "fact_stock_daily_basic", daily_basic)
    time.sleep(pause_sec)

    moneyflow = call_with_retry(lambda: pro.moneyflow(ts_code=ts_code, start_date=start_date, end_date=end_date))
    counts["moneyflow"] = upsert_df(conn, "fact_stock_moneyflow", moneyflow)
    time.sleep(pause_sec)

    return counts


def ingest_index_daily_basic(pro, conn: sqlite3.Connection, index_codes: Iterable[str], start_date: str, end_date: str, pause_sec: float) -> int:
    total = 0
    for code in index_codes:
        df = call_with_retry(lambda code=code: pro.index_dailybasic(ts_code=code, start_date=start_date, end_date=end_date))
        if not df.empty:
            df = df.rename(columns={"ts_code": "index_code"})
        total += upsert_df(conn, "fact_index_daily_basic", df)
        time.sleep(pause_sec)
    return total


def ingest_index_daily(pro, conn: sqlite3.Connection, index_codes: Iterable[str], start_date: str, end_date: str, pause_sec: float) -> int:
    total = 0
    for code in index_codes:
        df = call_with_retry(lambda code=code: pro.index_daily(ts_code=code, start_date=start_date, end_date=end_date))
        if not df.empty:
            df = df.rename(columns={"ts_code": "index_code"})
        total += upsert_df(conn, "fact_index_daily", df)
        time.sleep(pause_sec)
    return total


def ingest_sw_daily(pro, conn: sqlite3.Connection, start_date: str, end_date: str, pause_sec: float) -> int:
    df = call_with_retry(lambda: pro.sw_daily(start_date=start_date, end_date=end_date))
    if not df.empty:
        df = df.rename(columns={"ts_code": "sw_code", "name": "sw_name"})
    total = upsert_df(conn, "fact_sw_daily", df)
    time.sleep(pause_sec)
    return total


def safe_event_call(name: str, func):
    try:
        return call_with_retry(func), None
    except Exception as exc:
        print(f"skip event source {name}: {exc}")
        return pd.DataFrame(), str(exc)


def get_trade_dates(pro, start_date: str, end_date: str) -> List[str]:
    cal = call_with_retry(lambda: pro.trade_cal(exchange="SSE", start_date=start_date, end_date=end_date, is_open="1"))
    if cal is None or cal.empty:
        return []
    return sorted(cal["cal_date"].tolist())


def ingest_daily_basic_by_trade_date(pro, conn: sqlite3.Connection, trade_dates: List[str], pause_sec: float) -> int:
    total = 0
    for i, td in enumerate(trade_dates, 1):
        df = call_with_retry(lambda td=td: pro.daily_basic(trade_date=td))
        total += upsert_df(conn, "fact_stock_daily_basic", df)
        if i % 50 == 0:
            print(f"daily_basic progress: {i}/{len(trade_dates)}")
        time.sleep(pause_sec)
    return total


def ingest_moneyflow_by_trade_date(pro, conn: sqlite3.Connection, trade_dates: List[str], pause_sec: float) -> int:
    total = 0
    for i, td in enumerate(trade_dates, 1):
        df = call_with_retry(lambda td=td: pro.moneyflow(trade_date=td))
        total += upsert_df(conn, "fact_stock_moneyflow", df)
        if i % 50 == 0:
            print(f"moneyflow progress: {i}/{len(trade_dates)}")
        time.sleep(pause_sec)
    return total


def ingest_events(pro, conn: sqlite3.Connection, start_date: str, end_date: str, news_sources: List[str], pause_sec: float) -> Dict[str, int]:
    counts = {"announcement": 0, "report": 0, "news": 0, "limit": 0}

    anns, _ = safe_event_call("anns_d", lambda: pro.anns_d(start_date=start_date, end_date=end_date))
    if not anns.empty:
        anns = anns.rename(columns={"ann_date": "event_date"})
    counts["announcement"] = upsert_df(conn, "fact_event_announcement", anns)
    time.sleep(pause_sec)

    rpt, _ = safe_event_call("research_report", lambda: pro.research_report(start_date=start_date, end_date=end_date))
    if not rpt.empty:
        rpt = rpt.rename(columns={"trade_date": "event_date"})
    counts["report"] = upsert_df(conn, "fact_event_report", rpt)
    time.sleep(pause_sec)

    lim, _ = safe_event_call("limit_list_d", lambda: pro.limit_list_d(start_date=start_date, end_date=end_date))
    if not lim.empty:
        lim = lim.rename(columns={"limit": "limit_type"})
    counts["limit"] = upsert_df(conn, "fact_limit_list", lim)
    time.sleep(pause_sec)

    start_dt = dt.datetime.strptime(start_date, "%Y%m%d")
    end_dt = dt.datetime.strptime(end_date, "%Y%m%d") + dt.timedelta(days=1)
    start_text = start_dt.strftime("%Y-%m-%d 00:00:00")
    end_text = end_dt.strftime("%Y-%m-%d 00:00:00")

    all_news = []
    for src in news_sources:
        ndf, _ = safe_event_call(
            f"news:{src}",
            lambda src=src: pro.news(src=src, start_date=start_text, end_date=end_text),
        )
        if not ndf.empty:
            ndf["src"] = src
            ndf["event_date"] = pd.to_datetime(ndf["datetime"]).dt.strftime("%Y%m%d")
            all_news.append(ndf)
        time.sleep(pause_sec)
    if all_news:
        news_df = pd.concat(all_news, ignore_index=True)
    else:
        news_df = pd.DataFrame()
    counts["news"] = upsert_df(conn, "fact_event_news", news_df)

    return counts


def log_job(conn: sqlite3.Connection, job_name: str, start_time: str, status: str, rows_written: int, cursor_date: str, error_message: str = "") -> None:
    conn.execute(
        """
        INSERT INTO etl_job_log(job_name,start_time,end_time,status,cursor_date,rows_written,error_message)
        VALUES (?,?,?,?,?,?,?)
        """,
        (job_name, start_time, dt.datetime.now().isoformat(timespec="seconds"), status, cursor_date, rows_written, error_message),
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="AwareStock V1 ingestion")
    parser.add_argument("--years", type=int, default=5, help="How many years back to pull")
    parser.add_argument("--pause-sec", type=float, default=0.2, help="Sleep between API calls")
    parser.add_argument("--skip-events", action="store_true", help="Skip events tables")
    parser.add_argument("--price-adj", choices=["qfq", "hfq", "none"], default="qfq", help="Price adjustment for stock daily")
    parser.add_argument("--full-market", action="store_true", help="Ingest full market instead of sample universe")
    parser.add_argument("--stock-status", default="L", help="Comma separated list_status for stock_basic, e.g. L,P,D")
    args = parser.parse_args()

    end_date = ymd(0)
    start_date = (dt.datetime.now() - dt.timedelta(days=365 * args.years)).strftime("%Y%m%d")

    universe = load_universe()
    pro = get_pro_client()
    statuses = parse_statuses(args.stock_status)
    stock_basic_df = get_stock_basic_df(pro, statuses)
    if stock_basic_df.empty:
        raise RuntimeError("stock_basic is empty, cannot continue.")
    if args.full_market:
        stock_codes = sorted(stock_basic_df["ts_code"].dropna().unique().tolist())
    else:
        stock_codes = universe["stocks"]

    conn = sqlite3.connect(DB_FILE)
    conn.execute("PRAGMA journal_mode=WAL")

    started = dt.datetime.now().isoformat(timespec="seconds")
    total_rows = 0

    try:
        total_rows += ingest_trade_cal(pro, conn, start_date, end_date)
        if args.full_market:
            total_rows += ingest_stock_basic(pro, conn, stock_basic_df, None)
        else:
            total_rows += ingest_stock_basic(pro, conn, stock_basic_df, stock_codes)

        for i, code in enumerate(stock_codes, 1):
            c = ingest_stock_series(pro, conn, code, start_date, end_date, args.pause_sec, args.price_adj)
            total_rows += c["daily"]
            if not args.full_market:
                total_rows += c["daily_basic"] + c["moneyflow"]
            if i % 100 == 0:
                print(f"stock progress: {i}/{len(stock_codes)}")

        if args.full_market:
            trade_dates = get_trade_dates(pro, start_date, end_date)
            total_rows += ingest_daily_basic_by_trade_date(pro, conn, trade_dates, args.pause_sec)
            total_rows += ingest_moneyflow_by_trade_date(pro, conn, trade_dates, args.pause_sec)

        total_rows += ingest_index_daily(pro, conn, universe["indexes"], start_date, end_date, args.pause_sec)
        total_rows += ingest_index_daily_basic(pro, conn, universe["indexes"], start_date, end_date, args.pause_sec)
        total_rows += ingest_sw_daily(pro, conn, start_date, end_date, args.pause_sec)

        if not args.skip_events:
            ev = ingest_events(
                pro,
                conn,
                start_date,
                end_date,
                news_sources=["sina", "eastmoney", "cls"],
                pause_sec=args.pause_sec,
            )
            total_rows += sum(ev.values())

        log_job(conn, "ingest_v1", started, "success", total_rows, end_date)
        conn.commit()
        print(f"Ingestion completed. start={start_date} end={end_date} rows={total_rows}")
    except Exception as exc:
        log_job(conn, "ingest_v1", started, "failed", total_rows, end_date, str(exc))
        conn.commit()
        raise
    finally:
        conn.close()


if __name__ == "__main__":
    main()
