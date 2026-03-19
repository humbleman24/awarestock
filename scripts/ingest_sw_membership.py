#!/usr/bin/env python3
import argparse
import os
import sqlite3
import time
from pathlib import Path

import pandas as pd
import tushare as ts

ROOT = Path(__file__).resolve().parents[1]
DB_FILE = ROOT / "data" / "awarestock.db"


def get_pro_client():
    token = os.getenv("TUSHARE_TOKEN") or ts.get_token()
    if not token:
        raise RuntimeError("TUSHARE_TOKEN not found.")
    ts.set_token(token)
    return ts.pro_api(token)


def call_with_retry(func, retries: int = 6, base_sleep: int = 6):
    for i in range(retries):
        try:
            return func()
        except Exception as exc:
            wait = base_sleep * (i + 1)
            print(f"retry in {wait}s: {exc}")
            time.sleep(wait)
    raise RuntimeError("max retries exceeded")


def table_cols(conn: sqlite3.Connection, table: str):
    return [r[1] for r in conn.execute(f"PRAGMA table_info({table})").fetchall()]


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


def main() -> None:
    parser = argparse.ArgumentParser(description="Ingest SW sector membership bridge table")
    parser.add_argument("--src", default="SW2021,SW2014", help="Comma-separated index classification sources")
    parser.add_argument("--pause-sec", type=float, default=0.15, help="Sleep between API calls")
    args = parser.parse_args()

    pro = get_pro_client()
    conn = sqlite3.connect(DB_FILE)
    conn.execute("PRAGMA journal_mode=WAL")

    try:
        # 1) Sector dimension (multi-source, keep first source priority)
        src_list = [s.strip() for s in args.src.split(",") if s.strip()]
        classify_frames = []
        for src in src_list:
            df = call_with_retry(lambda src=src: pro.index_classify(src=src))
            if df is None or df.empty:
                continue
            df = df.copy()
            df["_src_order"] = src_list.index(src)
            classify_frames.append(df)

        if not classify_frames:
            raise RuntimeError(f"index_classify empty for src={args.src}")

        classify = pd.concat(classify_frames, ignore_index=True)
        classify = classify.sort_values(by=["_src_order"]).drop_duplicates(subset=["index_code"], keep="first")

        classify_df = classify.rename(
            columns={
                "index_code": "sw_code",
                "industry_name": "sw_name",
            }
        )
        classify_df = classify_df.drop(columns=["_src_order"], errors="ignore")

        # supplement legacy codes observed in fact_sw_daily but absent in classify
        missing_codes_df = pd.read_sql_query(
            """
            SELECT f.sw_code, f.sw_name
            FROM fact_sw_daily f
            LEFT JOIN (
                SELECT DISTINCT sw_code
                FROM dim_sw_sector
            ) x ON f.sw_code = x.sw_code
            WHERE x.sw_code IS NULL
            GROUP BY f.sw_code, f.sw_name
            """,
            conn,
        )
        if not missing_codes_df.empty:
            missing_codes_df["level"] = "UNK"
            missing_codes_df["parent_code"] = "0"
            classify_df = pd.concat([classify_df, missing_codes_df], ignore_index=True)
            classify_df = classify_df.drop_duplicates(subset=["sw_code"], keep="first")
        dim_rows = upsert_df(conn, "dim_sw_sector", classify_df)
        print(f"dim_sw_sector upsert: {dim_rows}")

        # Build lookup for enrichment
        sector_map = (
            classify_df[["sw_code", "sw_name", "level"]]
            .drop_duplicates(subset=["sw_code"])
            .set_index("sw_code")
            .to_dict(orient="index")
        )

        # 2) Membership bridge
        total = 0
        codes = sorted(classify["index_code"].dropna().unique().tolist())
        for i, sw_code in enumerate(codes, 1):
            df = call_with_retry(lambda sw_code=sw_code: pro.index_member(index_code=sw_code))
            if df is None or df.empty:
                continue

            df = df.rename(columns={"index_code": "sw_code", "con_code": "ts_code"})
            meta = sector_map.get(sw_code, {})
            df["sw_name"] = meta.get("sw_name")
            df["level"] = meta.get("level")
            df["source"] = "index_member"

            total += upsert_df(conn, "bridge_stock_sw", df)

            if i % 50 == 0:
                conn.commit()
                print(f"membership progress: {i}/{len(codes)} rows={total}")
            time.sleep(args.pause_sec)

        conn.commit()
        print(f"bridge_stock_sw upsert: {total}")
    finally:
        conn.close()


if __name__ == "__main__":
    main()
