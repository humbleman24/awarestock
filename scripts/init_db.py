#!/usr/bin/env python3
import sqlite3
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SQL_FILE = ROOT / "sql" / "init_schema.sql"
DB_FILE = ROOT / "data" / "awarestock.db"


def main() -> None:
    DB_FILE.parent.mkdir(parents=True, exist_ok=True)
    sql = SQL_FILE.read_text(encoding="utf-8")
    conn = sqlite3.connect(DB_FILE)
    try:
        conn.executescript(sql)
        conn.commit()
    finally:
        conn.close()
    print(f"Initialized DB: {DB_FILE}")


if __name__ == "__main__":
    main()
