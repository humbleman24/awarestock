#!/usr/bin/env python3
import argparse
import datetime as dt
import json
import os
import random
import sqlite3
import time
from pathlib import Path
from typing import Callable, Dict, List, Optional

import pandas as pd
import tushare as ts
import yaml

ROOT = Path(__file__).resolve().parents[1]
DB_FILE = ROOT / "data" / "awarestock.db"
UNIVERSE_FILE = ROOT / "config" / "universe_v1.yaml"
CHECKPOINT_FILE = ROOT / "data" / "text_ingest_checkpoint.json"


def now_str() -> str:
    return dt.datetime.now().isoformat(timespec="seconds")


def ymd_days_ago(days_ago: int) -> str:
    return (dt.datetime.now() - dt.timedelta(days=days_ago)).strftime("%Y%m%d")


def load_universe_codes() -> List[str]:
    data = yaml.safe_load(UNIVERSE_FILE.read_text(encoding="utf-8"))
    sectors = data.get("sectors", {})
    codes = sorted({c for items in sectors.values() for c in items})
    return codes


def load_name_keywords(conn: sqlite3.Connection, stock_codes: List[str]) -> List[str]:
    if not stock_codes:
        return []
    placeholders = ",".join(["?"] * len(stock_codes))
    rows = conn.execute(
        f"SELECT ts_code, symbol, name FROM dim_stock WHERE ts_code IN ({placeholders})",
        tuple(stock_codes),
    ).fetchall()
    keys = set()
    for ts_code, symbol, name in rows:
        if ts_code:
            keys.add(str(ts_code))
        if symbol:
            keys.add(str(symbol))
        if name:
            keys.add(str(name))
    keys.update(["上证", "深成指", "创业板", "沪深300", "中证500", "A股"])
    return sorted(k for k in keys if k)


def get_pro_client():
    token = os.getenv("TUSHARE_TOKEN") or ts.get_token()
    if not token:
        raise RuntimeError("TUSHARE_TOKEN not found.")
    ts.set_token(token)
    return ts.pro_api(token)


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
    sql = (
        f"INSERT OR REPLACE INTO {table} ({','.join(use_cols)}) "
        f"VALUES ({','.join(['?' for _ in use_cols])})"
    )
    conn.executemany(sql, frame.itertuples(index=False, name=None))
    return len(frame)


def load_checkpoint() -> Dict[str, str]:
    if not CHECKPOINT_FILE.exists():
        return {}
    try:
        return json.loads(CHECKPOINT_FILE.read_text(encoding="utf-8"))
    except Exception:
        return {}


def save_checkpoint(state: Dict[str, str]) -> None:
    CHECKPOINT_FILE.parent.mkdir(parents=True, exist_ok=True)
    CHECKPOINT_FILE.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")


def call_with_retry(
    fn: Callable[[], pd.DataFrame],
    endpoint: str,
    max_retries: int,
    base_sleep: float,
) -> Optional[pd.DataFrame]:
    for i in range(max_retries + 1):
        try:
            return fn()
        except Exception as exc:
            msg = str(exc)
            if "没有接口访问权限" in msg:
                print(f"[{endpoint}] no permission: {msg}")
                return None
            if "最多访问" in msg or "每分钟" in msg or "每小时" in msg or "Read timed out" in msg:
                wait = base_sleep * (i + 1) + random.uniform(0.0, 1.0)
                print(f"[{endpoint}] retry {i + 1}/{max_retries}, sleep {wait:.1f}s: {msg}")
                time.sleep(wait)
                continue
            wait = min(60.0, base_sleep * (i + 1))
            print(f"[{endpoint}] transient error, sleep {wait:.1f}s: {msg}")
            time.sleep(wait)
    print(f"[{endpoint}] max retries exceeded")
    return pd.DataFrame()


def month_chunks(start_date: str, end_date: str):
    cur = dt.datetime.strptime(start_date, "%Y%m%d").replace(day=1)
    end = dt.datetime.strptime(end_date, "%Y%m%d")
    while cur <= end:
        if cur.month == 12:
            month_end = cur.replace(day=31)
        else:
            month_end = cur.replace(month=cur.month + 1, day=1) - dt.timedelta(days=1)
        s = cur.strftime("%Y%m%d")
        e = min(month_end, end).strftime("%Y%m%d")
        yield s, e
        if cur.month == 12:
            cur = cur.replace(year=cur.year + 1, month=1, day=1)
        else:
            cur = cur.replace(month=cur.month + 1, day=1)


def day_chunks(start_date: str, end_date: str):
    cur = dt.datetime.strptime(start_date, "%Y%m%d")
    end = dt.datetime.strptime(end_date, "%Y%m%d")
    while cur <= end:
        d = cur.strftime("%Y%m%d")
        yield d
        cur += dt.timedelta(days=1)


def year_chunks(start_date: str, end_date: str):
    s = dt.datetime.strptime(start_date, "%Y%m%d")
    e = dt.datetime.strptime(end_date, "%Y%m%d")
    cur = s
    while cur <= e:
        y_end = dt.datetime(cur.year, 12, 31)
        b = min(y_end, e)
        yield cur.strftime("%Y%m%d"), b.strftime("%Y%m%d")
        cur = b + dt.timedelta(days=1)


def should_skip(checkpoint: Dict[str, str], key: str, chunk_end: str) -> bool:
    return checkpoint.get(key, "") >= chunk_end


def set_done(checkpoint: Dict[str, str], key: str, chunk_end: str) -> None:
    checkpoint[key] = chunk_end
    save_checkpoint(checkpoint)


def ingest_announcements(
    pro,
    conn: sqlite3.Connection,
    stock_set: set,
    start_date: str,
    end_date: str,
    checkpoint: Dict[str, str],
    pause_sec: float,
    max_retries: int,
    base_sleep: float,
) -> int:
    key = "anns_d"
    total = 0
    for s, e in month_chunks(start_date, end_date):
        if should_skip(checkpoint, key, e):
            continue
        df = call_with_retry(lambda s=s, e=e: pro.anns_d(start_date=s, end_date=e), key, max_retries, base_sleep)
        if df is None:
            break
        if df is not None and not df.empty:
            df = df[df["ts_code"].isin(stock_set)].copy()
            df = df.rename(columns={"ann_date": "event_date"})
            total += upsert_df(conn, "fact_event_announcement", df)
            conn.commit()
        set_done(checkpoint, key, e)
        time.sleep(pause_sec)
    return total


def ingest_reports(
    pro,
    conn: sqlite3.Connection,
    stock_set: set,
    start_date: str,
    end_date: str,
    checkpoint: Dict[str, str],
    pause_sec: float,
    max_retries: int,
    base_sleep: float,
) -> int:
    key = "research_report"
    total = 0
    for s, e in month_chunks(start_date, end_date):
        if should_skip(checkpoint, key, e):
            continue
        df = call_with_retry(
            lambda s=s, e=e: pro.research_report(start_date=s, end_date=e),
            key,
            max_retries,
            base_sleep,
        )
        if df is None:
            break
        if df is not None and not df.empty:
            df = df[df["ts_code"].isin(stock_set)].copy()
            df = df.rename(columns={"trade_date": "event_date"})
            total += upsert_df(conn, "fact_event_report", df)
            conn.commit()
        set_done(checkpoint, key, e)
        time.sleep(pause_sec)
    return total


def ingest_limit_list(
    pro,
    conn: sqlite3.Connection,
    stock_set: set,
    start_date: str,
    end_date: str,
    checkpoint: Dict[str, str],
    pause_sec: float,
    max_retries: int,
    base_sleep: float,
) -> int:
    key = "limit_list_d"
    total = 0
    fail_streak = 0
    for s, e in month_chunks(start_date, end_date):
        if should_skip(checkpoint, key, e):
            continue
        df = call_with_retry(lambda s=s, e=e: pro.limit_list_d(start_date=s, end_date=e), key, max_retries, base_sleep)
        if df is None:
            break
        if df is not None and not df.empty:
            fail_streak = 0
            df = df[df["ts_code"].isin(stock_set)].copy()
            df = df.rename(columns={"limit": "limit_type"})
            total += upsert_df(conn, "fact_limit_list", df)
            conn.commit()
        else:
            fail_streak += 1
            if fail_streak >= 3 and total == 0:
                print(f"[{key}] likely blocked by permission/rate tier, stop endpoint.")
                break
        set_done(checkpoint, key, e)
        time.sleep(pause_sec)
    return total


def news_match(df: pd.DataFrame, keywords: List[str]) -> pd.DataFrame:
    if df is None or df.empty:
        return pd.DataFrame()
    if not keywords:
        return df
    patt = "|".join([k.replace("|", "") for k in keywords if k])
    if not patt:
        return df
    title = df.get("title", pd.Series([""] * len(df))).fillna("")
    content = df.get("content", pd.Series([""] * len(df))).fillna("")
    channels = df.get("channels", pd.Series([""] * len(df))).fillna("")
    mask = title.str.contains(patt, regex=True) | content.str.contains(patt, regex=True) | channels.str.contains(
        "A股|沪深|上证|深证|创业板", regex=True
    )
    return df[mask].copy()


def ingest_news(
    pro,
    conn: sqlite3.Connection,
    start_date: str,
    end_date: str,
    checkpoint: Dict[str, str],
    pause_sec: float,
    max_retries: int,
    base_sleep: float,
    keywords: List[str],
) -> int:
    total = 0
    sources = ["sina", "eastmoney", "cls"]
    for src in sources:
        key = f"news:{src}"
        fail_streak = 0
        for s, e in year_chunks(start_date, end_date):
            if should_skip(checkpoint, key, e):
                continue
            s_text = dt.datetime.strptime(s, "%Y%m%d").strftime("%Y-%m-%d 00:00:00")
            e_text = (dt.datetime.strptime(e, "%Y%m%d") + dt.timedelta(days=1)).strftime("%Y-%m-%d 00:00:00")
            df = call_with_retry(
                lambda src=src, s_text=s_text, e_text=e_text: pro.news(src=src, start_date=s_text, end_date=e_text),
                key,
                max_retries,
                base_sleep,
            )
            if df is None:
                break
            if df is not None and not df.empty:
                df = news_match(df, keywords)
                if not df.empty:
                    fail_streak = 0
                    df["src"] = src
                    df["event_date"] = pd.to_datetime(df["datetime"]).dt.strftime("%Y%m%d")
                    total += upsert_df(conn, "fact_event_news", df)
                    conn.commit()
                else:
                    fail_streak += 1
            else:
                fail_streak += 1
            if fail_streak >= 2:
                print(f"[{key}] likely blocked or no usable data for current tier, stop source.")
                break
            set_done(checkpoint, key, e)
            time.sleep(pause_sec)
    return total


def log_job(
    conn: sqlite3.Connection,
    job_name: str,
    start_time: str,
    status: str,
    rows_written: int,
    cursor_date: str,
    error_message: str = "",
) -> None:
    conn.execute(
        """
        INSERT INTO etl_job_log(job_name,start_time,end_time,status,cursor_date,rows_written,error_message)
        VALUES (?,?,?,?,?,?,?)
        """,
        (job_name, start_time, now_str(), status, cursor_date, rows_written, error_message),
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="Ingest text/event data with retry + checkpoint")
    parser.add_argument("--years", type=int, default=5)
    parser.add_argument("--pause-sec", type=float, default=0.4)
    parser.add_argument("--max-retries", type=int, default=8)
    parser.add_argument("--base-sleep", type=float, default=8.0)
    parser.add_argument("--skip-news", action="store_true")
    parser.add_argument("--skip-ann", action="store_true")
    parser.add_argument("--skip-report", action="store_true")
    parser.add_argument("--skip-limit", action="store_true")
    args = parser.parse_args()

    end_date = ymd_days_ago(0)
    start_date = (dt.datetime.now() - dt.timedelta(days=365 * args.years)).strftime("%Y%m%d")
    started = now_str()

    stock_codes = load_universe_codes()
    stock_set = set(stock_codes)

    pro = get_pro_client()
    conn = sqlite3.connect(DB_FILE)
    conn.execute("PRAGMA journal_mode=WAL")

    checkpoint = load_checkpoint()
    total = 0

    try:
        keywords = load_name_keywords(conn, stock_codes)
        print(f"job start: {started}, range={start_date}~{end_date}, stocks={len(stock_set)}")

        # phase 1: stock + market text data
        if not args.skip_ann:
            total += ingest_announcements(
                pro,
                conn,
                stock_set,
                start_date,
                end_date,
                checkpoint,
                args.pause_sec,
                args.max_retries,
                args.base_sleep,
            )
            print(f"announcement rows={total}")

        if not args.skip_report:
            r = ingest_reports(
                pro,
                conn,
                stock_set,
                start_date,
                end_date,
                checkpoint,
                args.pause_sec,
                args.max_retries,
                args.base_sleep,
            )
            total += r
            print(f"report rows={r}, total={total}")

        if not args.skip_limit:
            l = ingest_limit_list(
                pro,
                conn,
                stock_set,
                start_date,
                end_date,
                checkpoint,
                args.pause_sec,
                args.max_retries,
                args.base_sleep,
            )
            total += l
            print(f"limit rows={l}, total={total}")

        # phase 2: board/news after core stock-market
        if not args.skip_news:
            n = ingest_news(
                pro,
                conn,
                start_date,
                end_date,
                checkpoint,
                args.pause_sec,
                args.max_retries,
                args.base_sleep,
                keywords,
            )
            total += n
            print(f"news rows={n}, total={total}")

        log_job(conn, "ingest_text_v1", started, "success", total, end_date)
        conn.commit()
        print(f"job success: rows={total}")
    except Exception as exc:
        log_job(conn, "ingest_text_v1", started, "failed", total, end_date, str(exc))
        conn.commit()
        raise
    finally:
        conn.close()


if __name__ == "__main__":
    main()
