#!/usr/bin/env python3
import argparse
import datetime as dt
import json
import os
import re
import sqlite3
import sys
import time
from pathlib import Path
from typing import Dict, Iterable, List, Optional

import pandas as pd
import tushare as ts
import yaml

ROOT = Path(__file__).resolve().parents[1]
DB_FILE = ROOT / "data" / "awarestock.db"
UNIVERSE_FILE = ROOT / "config" / "universe_v1.yaml"
LOCAL_FINNLP_PATH = ROOT / "third_party" / "FinNLP"

if LOCAL_FINNLP_PATH.exists():
    sys.path.append(str(LOCAL_FINNLP_PATH))


def load_universe_codes() -> List[str]:
    data = yaml.safe_load(UNIVERSE_FILE.read_text(encoding="utf-8"))
    sectors = data.get("sectors", {})
    return sorted({c for items in sectors.values() for c in items})


def load_stock_name_map(db_path: Path, codes: List[str]) -> Dict[str, str]:
    if not codes:
        return {}
    conn = sqlite3.connect(db_path)
    try:
        placeholders = ",".join(["?"] * len(codes))
        rows = conn.execute(
            f"SELECT ts_code, name FROM dim_stock WHERE ts_code IN ({placeholders})",
            tuple(codes),
        ).fetchall()
        return {r[0]: (r[1] or "") for r in rows}
    finally:
        conn.close()


def get_pro_client():
    token = os.getenv("TUSHARE_TOKEN") or ts.get_token()
    if not token:
        raise RuntimeError("TUSHARE_TOKEN not found.")
    ts.set_token(token)
    return ts.pro_api(token)


def normalize_stock_keyword(ts_code: str) -> str:
    return ts_code.split(".")[0]


def safe_to_ymd(value) -> str:
    if value is None or value == "":
        return ""
    try:
        s = str(value)
        if len(s) == 8 and s.isdigit():
            return s
        # eastmoney time can be "MM-DD HH:MM", add current year
        if re.match(r"^\d{2}-\d{2}\s+\d{2}:\d{2}$", s):
            s = f"{dt.datetime.now().year}-{s}"
        d = pd.to_datetime(value, errors="coerce")
        if pd.isna(d):
            d = pd.to_datetime(s, errors="coerce")
        if pd.isna(d):
            return ""
        return d.strftime("%Y%m%d")
    except Exception:
        return ""


def fetch_finnlp_multi(ts_code: str, stock_name: str, rounds: int) -> pd.DataFrame:
    try:
        from finnlp.data_sources.news.yicai_streaming import Yicai_Streaming
        from finnlp.data_sources.news.eastmoney_streaming import Eastmoney_Streaming
    except Exception as exc:
        raise RuntimeError(f"finnlp import failed: {exc}")
    rows = []
    code_key = normalize_stock_keyword(ts_code)

    # 1) yicai: by code + name
    keywords = [code_key]
    n = (stock_name or "").strip()
    if n:
        keywords.append(n)
    for kw in keywords:
        ds = Yicai_Streaming()
        ds.download_streaming_search(keyword=kw, rounds=rounds)
        df = ds.dataframe if hasattr(ds, "dataframe") else pd.DataFrame()
        if df is None or df.empty:
            continue
        for rec in df.to_dict(orient="records"):
            title = str(rec.get("title") or "").strip()
            if not title:
                continue
            ymd = safe_to_ymd(rec.get("creationDate") or rec.get("datetime") or rec.get("date"))
            content = str(rec.get("desc") or rec.get("content") or "").strip()
            channels = json.dumps(
                {
                    "provider": "finnlp_yicai",
                    "keyword": kw,
                    "author": rec.get("author"),
                    "tags": rec.get("tags"),
                    "url": rec.get("url"),
                },
                ensure_ascii=False,
            )
            rows.append(
                {
                    "event_date": ymd,
                    "src": "yicai_finnlp",
                    "title": title,
                    "content": content,
                    "channels": channels,
                    "related_ts_code": ts_code,
                    "event_type": "news",
                }
            )

    # 2) eastmoney: by stock code
    em = Eastmoney_Streaming()
    em.download_streaming_stock(stock=code_key, rounds=rounds)
    emdf = em.dataframe if hasattr(em, "dataframe") else pd.DataFrame()
    if emdf is not None and not emdf.empty:
        for rec in emdf.to_dict(orient="records"):
            title = str(rec.get("title") or "").strip()
            if not title:
                continue
            ymd = safe_to_ymd(rec.get("create time") or rec.get("datetime") or rec.get("date"))
            content = str(rec.get("comments") or "").strip()
            channels = json.dumps(
                {
                    "provider": "finnlp_eastmoney",
                    "author": rec.get("author"),
                    "url": rec.get("content link"),
                    "read_amount": rec.get("read amount"),
                },
                ensure_ascii=False,
            )
            rows.append(
                {
                    "event_date": ymd,
                    "src": "eastmoney_finnlp",
                    "title": title,
                    "content": content,
                    "channels": channels,
                    "related_ts_code": ts_code,
                    "event_type": "news",
                }
            )

    if not rows:
        return pd.DataFrame()
    return pd.DataFrame(rows).drop_duplicates(subset=["event_date", "title", "related_ts_code", "src"])


def fetch_tushare_news(pro, ts_code: str, start_date: str, end_date: str, src: str = "sina") -> pd.DataFrame:
    start_text = dt.datetime.strptime(start_date, "%Y%m%d").strftime("%Y-%m-%d 00:00:00")
    end_text = (dt.datetime.strptime(end_date, "%Y%m%d") + dt.timedelta(days=1)).strftime("%Y-%m-%d 00:00:00")
    df = pro.news(src=src, start_date=start_text, end_date=end_text)
    if df is None or df.empty:
        return pd.DataFrame()
    key = normalize_stock_keyword(ts_code)
    t = df["title"].fillna("") if "title" in df.columns else pd.Series([""] * len(df))
    c = df["content"].fillna("") if "content" in df.columns else pd.Series([""] * len(df))
    mask = t.str.contains(key, regex=False) | c.str.contains(key, regex=False)
    out = df[mask].copy()
    if out.empty:
        return pd.DataFrame()
    out["event_date"] = pd.to_datetime(out["datetime"], errors="coerce").dt.strftime("%Y%m%d")
    out["src"] = f"tushare_{src}"
    out["related_ts_code"] = ts_code
    out["event_type"] = "news"
    out["channels"] = out.get("channels", "").astype(str)
    out["content"] = out.get("content", "").astype(str)
    out["title"] = out.get("title", "").astype(str)
    return out[["event_date", "src", "title", "content", "channels", "related_ts_code", "event_type"]]


def ensure_news_tables(conn: sqlite3.Connection) -> None:
    conn.executescript(
        """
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

        CREATE INDEX IF NOT EXISTS idx_news_finnlp_date ON fact_event_news_finnlp(event_date);
        CREATE INDEX IF NOT EXISTS idx_news_tushare_date ON fact_event_news_tushare(event_date);

        CREATE UNIQUE INDEX IF NOT EXISTS uq_news_finnlp_dedup
        ON fact_event_news_finnlp(event_date, src, title, COALESCE(related_ts_code, ''));

        CREATE UNIQUE INDEX IF NOT EXISTS uq_news_tushare_dedup
        ON fact_event_news_tushare(event_date, src, title, COALESCE(related_ts_code, ''));

        CREATE VIEW IF NOT EXISTS vw_fact_event_news_all AS
        SELECT event_id, event_date, src, title, content, channels, related_ts_code, event_type, 'finnlp' AS provider
        FROM fact_event_news_finnlp
        UNION ALL
        SELECT event_id, event_date, src, title, content, channels, related_ts_code, event_type, 'tushare' AS provider
        FROM fact_event_news_tushare;
        """
    )


def insert_news_dedup(conn: sqlite3.Connection, df: pd.DataFrame, table_name: str) -> int:
    if df is None or df.empty:
        return 0
    sql = """
    INSERT INTO {table}(event_date,src,title,content,channels,related_ts_code,event_type)
    SELECT ?,?,?,?,?,?,?
    WHERE NOT EXISTS (
      SELECT 1 FROM {table}
      WHERE event_date = ?
        AND src = ?
        AND title = ?
        AND COALESCE(related_ts_code,'') = COALESCE(?, '')
    )
    """.format(table=table_name)
    rows = 0
    for r in df.to_dict(orient="records"):
        event_date = r.get("event_date") or ""
        src = r.get("src") or ""
        title = r.get("title") or ""
        content = r.get("content") or ""
        channels = r.get("channels") or ""
        related = r.get("related_ts_code") or ""
        event_type = r.get("event_type") or "news"
        cur = conn.execute(
            sql,
            (
                event_date,
                src,
                title,
                content,
                channels,
                related,
                event_type,
                event_date,
                src,
                title,
                related,
            ),
        )
        rows += cur.rowcount
    return rows


def run_with_retry(fn, endpoint: str, retries: int = 3, sleep_sec: float = 8.0):
    for i in range(retries + 1):
        try:
            return fn()
        except Exception as exc:
            msg = str(exc)
            if "没有接口访问权限" in msg:
                print(f"[{endpoint}] no permission: {msg}")
                return pd.DataFrame()
            wait = sleep_sec * (i + 1)
            print(f"[{endpoint}] retry in {wait:.1f}s: {msg}")
            time.sleep(wait)
    print(f"[{endpoint}] max retries exceeded")
    return pd.DataFrame()


def main() -> None:
    parser = argparse.ArgumentParser(description="News ingestion with compatible providers (finnlp/tushare).")
    parser.add_argument("--provider", choices=["finnlp", "tushare"], default="finnlp")
    parser.add_argument("--years", type=int, default=5)
    parser.add_argument("--rounds", type=int, default=2, help="FinNLP fetch rounds per stock")
    parser.add_argument("--tushare-src", default="sina", help="Tushare news source when provider=tushare")
    parser.add_argument("--limit-stocks", type=int, default=0, help="0 means all sample stocks")
    parser.add_argument("--pause-sec", type=float, default=1.0)
    args = parser.parse_args()

    codes = load_universe_codes()
    if args.limit_stocks > 0:
        codes = codes[: args.limit_stocks]
    name_map = load_stock_name_map(DB_FILE, codes)

    start_date = (dt.datetime.now() - dt.timedelta(days=365 * args.years)).strftime("%Y%m%d")
    end_date = dt.datetime.now().strftime("%Y%m%d")

    pro = get_pro_client() if args.provider == "tushare" else None
    conn = sqlite3.connect(DB_FILE)
    conn.execute("PRAGMA journal_mode=WAL")
    ensure_news_tables(conn)
    target_table = "fact_event_news_finnlp" if args.provider == "finnlp" else "fact_event_news_tushare"

    total = 0
    started = dt.datetime.now().isoformat(timespec="seconds")
    print(f"news_compat start: provider={args.provider}, stocks={len(codes)}, range={start_date}~{end_date}")

    try:
        for i, code in enumerate(codes, 1):
            endpoint = f"{args.provider}:{code}"
            if args.provider == "finnlp":
                stock_name = name_map.get(code, "")
                df = run_with_retry(
                    lambda code=code, stock_name=stock_name: fetch_finnlp_multi(code, stock_name, args.rounds),
                    endpoint,
                )
            else:
                df = run_with_retry(
                    lambda code=code: fetch_tushare_news(pro, code, start_date, end_date, src=args.tushare_src),
                    endpoint,
                )
            wrote = insert_news_dedup(conn, df, target_table)
            total += wrote
            if i % 10 == 0:
                conn.commit()
                print(f"progress: {i}/{len(codes)} wrote={wrote} total={total}")
            time.sleep(args.pause_sec)
        conn.commit()
        conn.execute(
            """
            INSERT INTO etl_job_log(job_name,start_time,end_time,status,cursor_date,rows_written,error_message)
            VALUES (?,?,?,?,?,?,?)
            """,
            (f"ingest_news_compat_{args.provider}", started, dt.datetime.now().isoformat(timespec="seconds"), "success", end_date, total, ""),
        )
        conn.commit()
        print(f"news_compat done: total_rows={total}")
    except Exception as exc:
        conn.execute(
            """
            INSERT INTO etl_job_log(job_name,start_time,end_time,status,cursor_date,rows_written,error_message)
            VALUES (?,?,?,?,?,?,?)
            """,
            (f"ingest_news_compat_{args.provider}", started, dt.datetime.now().isoformat(timespec="seconds"), "failed", end_date, total, str(exc)),
        )
        conn.commit()
        raise
    finally:
        conn.close()


if __name__ == "__main__":
    main()
