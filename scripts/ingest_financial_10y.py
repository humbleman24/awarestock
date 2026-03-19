#!/usr/bin/env python3
import argparse
import datetime as dt
import json
import os
import sqlite3
import time
from pathlib import Path
from typing import Dict, List

import pandas as pd
import tushare as ts
import yaml

ROOT = Path(__file__).resolve().parents[1]
DB_FILE = ROOT / "data" / "awarestock.db"
UNIVERSE_FILE = ROOT / "config" / "universe_v1.yaml"
CHECKPOINT_FILE = ROOT / "data" / "financial_ingest_checkpoint.json"


def load_universe_codes() -> List[str]:
    data = yaml.safe_load(UNIVERSE_FILE.read_text(encoding="utf-8"))
    sectors = data.get("sectors", {})
    return sorted({c for items in sectors.values() for c in items})


def now_str() -> str:
    return dt.datetime.now().isoformat(timespec="seconds")


def get_pro_client():
    token = os.getenv("TUSHARE_TOKEN") or ts.get_token()
    if not token:
        raise RuntimeError("TUSHARE_TOKEN not found.")
    ts.set_token(token)
    return ts.pro_api(token)


def load_checkpoint() -> Dict[str, str]:
    if not CHECKPOINT_FILE.exists():
        return {}
    try:
        return json.loads(CHECKPOINT_FILE.read_text(encoding="utf-8"))
    except Exception:
        return {}


def save_checkpoint(cp: Dict[str, str]) -> None:
    CHECKPOINT_FILE.parent.mkdir(parents=True, exist_ok=True)
    CHECKPOINT_FILE.write_text(json.dumps(cp, ensure_ascii=False, indent=2), encoding="utf-8")


def call_with_retry(fn, endpoint: str, retries: int = 8, base_sleep: float = 8.0):
    for i in range(retries + 1):
        try:
            return fn()
        except Exception as exc:
            msg = str(exc)
            if "没有接口访问权限" in msg:
                print(f"[{endpoint}] no permission: {msg}")
                return None
            if "每分钟最多访问" in msg or "每小时最多访问" in msg or "每天最多访问" in msg or "最多访问" in msg:
                wait = base_sleep * (i + 1)
                print(f"[{endpoint}] rate-limited, retry in {wait:.1f}s: {msg}")
                time.sleep(wait)
                continue
            wait = min(60.0, base_sleep * (i + 1))
            print(f"[{endpoint}] transient error, retry in {wait:.1f}s: {msg}")
            time.sleep(wait)
    print(f"[{endpoint}] max retries exceeded")
    return pd.DataFrame()


def upsert_financial_raw(conn: sqlite3.Connection, source_api: str, ts_code: str, df: pd.DataFrame) -> int:
    if df is None or df.empty:
        return 0
    rows = 0
    sql = """
    INSERT OR REPLACE INTO fact_financial_raw(
      source_api, ts_code, ann_date, f_ann_date, end_date, report_type, update_flag, period, payload_json, updated_at
    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """
    now = now_str()
    values = []
    for rec in df.to_dict(orient="records"):
        ann_date = str(rec.get("ann_date") or "")
        f_ann_date = str(rec.get("f_ann_date") or "")
        end_date = str(rec.get("end_date") or "")
        report_type = str(rec.get("report_type") or "")
        update_flag = str(rec.get("update_flag") or "")
        period = str(rec.get("period") or end_date or "")
        payload_json = json.dumps(rec, ensure_ascii=False)
        values.append(
            (
                source_api,
                ts_code,
                ann_date,
                f_ann_date,
                end_date,
                report_type,
                update_flag,
                period,
                payload_json,
                now,
            )
        )
    conn.executemany(sql, values)
    rows += len(values)
    return rows


def try_endpoint(pro, api: str, ts_code: str, start_date: str, end_date: str):
    fn = getattr(pro, api)
    # Priority: ts_code + start/end
    try:
        return fn(ts_code=ts_code, start_date=start_date, end_date=end_date)
    except Exception:
        pass
    # Fallback: ts_code only
    try:
        return fn(ts_code=ts_code)
    except Exception:
        pass
    # Fallback: ts_code + period(latest year-end)
    year = end_date[:4]
    try:
        return fn(ts_code=ts_code, period=f"{year}1231")
    except Exception:
        raise


def main() -> None:
    parser = argparse.ArgumentParser(description="Ingest 10y financial data to fact_financial_raw")
    parser.add_argument("--years", type=int, default=10)
    parser.add_argument("--pause-sec", type=float, default=0.2)
    args = parser.parse_args()

    end_date = dt.datetime.now().strftime("%Y%m%d")
    start_date = (dt.datetime.now() - dt.timedelta(days=365 * args.years)).strftime("%Y%m%d")
    apis = [
        "income",
        "balancesheet",
        "cashflow",
        "forecast",
        "express",
        "dividend",
        "fina_indicator",
        "fina_audit",
        "fina_mainbz",
        "disclosure_date",
    ]

    pro = get_pro_client()
    codes = load_universe_codes()
    conn = sqlite3.connect(DB_FILE)
    conn.execute("PRAGMA journal_mode=WAL")

    checkpoint = load_checkpoint()
    total = 0
    started = now_str()
    print(f"financial ingest start: {started}, years={args.years}, stocks={len(codes)}")

    try:
        for api in apis:
            blocked = False
            for i, code in enumerate(codes, 1):
                cp_key = f"{api}:{code}"
                if checkpoint.get(cp_key) == "done":
                    continue

                endpoint = f"{api}:{code}"
                df = call_with_retry(
                    lambda api=api, code=code: try_endpoint(pro, api, code, start_date, end_date),
                    endpoint,
                    retries=8,
                    base_sleep=8.0,
                )
                if df is None:
                    blocked = True
                    break

                wrote = upsert_financial_raw(conn, api, code, df if df is not None else pd.DataFrame())
                total += wrote
                checkpoint[cp_key] = "done"
                save_checkpoint(checkpoint)

                if i % 10 == 0:
                    conn.commit()
                    print(f"{api} progress: {i}/{len(codes)}, wrote={wrote}, total={total}")
                time.sleep(args.pause_sec)

            conn.commit()
            if blocked:
                print(f"{api} blocked by permission, skip remaining stocks for this api.")
                for code in codes:
                    checkpoint[f"{api}:{code}"] = "blocked"
                save_checkpoint(checkpoint)

        conn.execute(
            """
            INSERT INTO etl_job_log(job_name,start_time,end_time,status,cursor_date,rows_written,error_message)
            VALUES (?,?,?,?,?,?,?)
            """,
            ("ingest_financial_10y", started, now_str(), "success", end_date, total, ""),
        )
        conn.commit()
        print(f"financial ingest done: rows={total}")
    except Exception as exc:
        conn.execute(
            """
            INSERT INTO etl_job_log(job_name,start_time,end_time,status,cursor_date,rows_written,error_message)
            VALUES (?,?,?,?,?,?,?)
            """,
            ("ingest_financial_10y", started, now_str(), "failed", end_date, total, str(exc)),
        )
        conn.commit()
        raise
    finally:
        conn.close()


if __name__ == "__main__":
    main()
