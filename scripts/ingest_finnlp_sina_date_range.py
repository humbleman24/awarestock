#!/usr/bin/env python3
import argparse
import datetime as dt
import json
import sqlite3
import sys
from pathlib import Path
from typing import Dict, List, Set

import pandas as pd
import yaml

ROOT = Path(__file__).resolve().parents[1]
DB_FILE = ROOT / "data" / "awarestock.db"
UNIVERSE_FILE = ROOT / "config" / "universe_v1.yaml"
LOCAL_FINNLP_PATH = ROOT / "third_party" / "FinNLP"

if LOCAL_FINNLP_PATH.exists():
    sys.path.append(str(LOCAL_FINNLP_PATH))


def ensure_tables(conn: sqlite3.Connection) -> None:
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
        CREATE UNIQUE INDEX IF NOT EXISTS uq_event_news_finnlp_dedup
        ON fact_event_news_finnlp(event_date, src, title, COALESCE(related_ts_code, ''));
        """
    )


def load_universe_codes() -> List[str]:
    data = yaml.safe_load(UNIVERSE_FILE.read_text(encoding="utf-8"))
    sectors = data.get("sectors", {})
    return sorted({c for items in sectors.values() for c in items})


def load_stock_map(conn: sqlite3.Connection, codes: List[str]) -> Dict[str, str]:
    if not codes:
        return {}
    placeholders = ",".join(["?"] * len(codes))
    rows = conn.execute(
        f"SELECT ts_code, COALESCE(name,'') FROM dim_stock WHERE ts_code IN ({placeholders})",
        tuple(codes),
    ).fetchall()
    return {r[0]: r[1] for r in rows}


def safe_to_ymd(value) -> str:
    if value is None:
        return ""
    try:
        d = pd.to_datetime(value, errors="coerce")
        if pd.isna(d):
            return ""
        return d.strftime("%Y%m%d")
    except Exception:
        return ""


def build_matchers(stock_map: Dict[str, str]):
    code_pairs = [(ts, ts.split(".")[0]) for ts in stock_map.keys()]
    name_pairs = [(ts, n.strip()) for ts, n in stock_map.items() if (n or "").strip()]
    return code_pairs, name_pairs


def match_related_codes(text: str, code_pairs, name_pairs) -> Set[str]:
    if not text:
        return set()
    hit = set()
    for ts, c6 in code_pairs:
        if c6 and c6 in text:
            hit.add(ts)
    for ts, name in name_pairs:
        if name and name in text:
            hit.add(ts)
    return hit


def insert_rows(conn: sqlite3.Connection, rows: List[dict]) -> int:
    if not rows:
        return 0
    sql = """
    INSERT INTO fact_event_news_finnlp(event_date,src,title,content,channels,related_ts_code,event_type)
    SELECT ?,?,?,?,?,?,?
    WHERE NOT EXISTS (
      SELECT 1 FROM fact_event_news_finnlp
      WHERE event_date = ?
        AND src = ?
        AND title = ?
        AND COALESCE(related_ts_code,'') = COALESCE(?, '')
    )
    """
    wrote = 0
    for r in rows:
        cur = conn.execute(
            sql,
            (
                r["event_date"],
                r["src"],
                r["title"],
                r["content"],
                r["channels"],
                r["related_ts_code"],
                "news",
                r["event_date"],
                r["src"],
                r["title"],
                r["related_ts_code"],
            ),
        )
        wrote += cur.rowcount
    return wrote


def main() -> None:
    parser = argparse.ArgumentParser(description="Ingest long-range news from FinNLP Sina_Finance_Date_Range")
    parser.add_argument("--start-date", required=True, help="YYYY-MM-DD")
    parser.add_argument("--end-date", required=True, help="YYYY-MM-DD")
    parser.add_argument("--with-content", action="store_true", help="Fetch article body (slower)")
    parser.add_argument("--use-proxy", default="none", choices=["none", "china_free"])
    parser.add_argument("--max-retry", type=int, default=5)
    parser.add_argument("--proxy-pages", type=int, default=3)
    parser.add_argument("--keep-unmatched", action="store_true", help="Keep records not matched to sample stocks")
    args = parser.parse_args()

    from finnlp.data_sources.news.sina_finance_date_range import Sina_Finance_Date_Range

    conn = sqlite3.connect(DB_FILE)
    conn.execute("PRAGMA journal_mode=WAL")
    ensure_tables(conn)

    codes = load_universe_codes()
    stock_map = load_stock_map(conn, codes)
    code_pairs, name_pairs = build_matchers(stock_map)

    cfg = {}
    if args.use_proxy != "none":
        cfg = {"use_proxy": args.use_proxy, "max_retry": args.max_retry, "proxy_pages": args.proxy_pages}

    print(f"sina_date_range start: {args.start_date} -> {args.end_date}, with_content={args.with_content}, proxy={args.use_proxy}")
    dl = Sina_Finance_Date_Range(cfg)
    dl.download_date_range_all(args.start_date, args.end_date)
    if args.with_content:
        dl.gather_content()
    df = dl.dataframe if hasattr(dl, "dataframe") else pd.DataFrame()
    if df is None or df.empty:
        print("sina_date_range done: fetched=0 wrote=0")
        conn.close()
        return

    rows = []
    for rec in df.to_dict(orient="records"):
        title = str(rec.get("title") or "").strip()
        if not title:
            continue
        content = str(rec.get("content") or "").strip()
        event_date = (
            safe_to_ymd(rec.get("ctime"))
            or safe_to_ymd(rec.get("mtime"))
            or safe_to_ymd(rec.get("intime"))
            or safe_to_ymd(rec.get("datetime"))
            or safe_to_ymd(rec.get("date"))
        )
        txt = f"{title}\n{content}"
        matched = match_related_codes(txt, code_pairs, name_pairs)
        channels = json.dumps(
            {
                "provider": "finnlp_sina_date_range",
                "url": rec.get("url"),
                "author": rec.get("author"),
                "source": rec.get("source"),
            },
            ensure_ascii=False,
        )
        if matched:
            for ts_code in matched:
                rows.append(
                    {
                        "event_date": event_date,
                        "src": "sina_finance_finnlp",
                        "title": title,
                        "content": content,
                        "channels": channels,
                        "related_ts_code": ts_code,
                    }
                )
        elif args.keep_unmatched:
            rows.append(
                {
                    "event_date": event_date,
                    "src": "sina_finance_finnlp",
                    "title": title,
                    "content": content,
                    "channels": channels,
                    "related_ts_code": "",
                }
            )

    wrote = insert_rows(conn, rows)
    conn.commit()
    print(f"sina_date_range done: fetched={len(df)} rows_prepared={len(rows)} wrote={wrote}")
    conn.close()


if __name__ == "__main__":
    main()
