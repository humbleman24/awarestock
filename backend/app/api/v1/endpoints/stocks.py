import json
from typing import Optional

from fastapi import APIRouter, Query

from backend.app.db.session import db

router = APIRouter()


@router.get("/search")
async def search_stocks(q: str = Query(..., min_length=1)) -> list[dict]:
    query = """
    SELECT ts_code, symbol, name, industry, market
    FROM dim_stock
    WHERE ts_code LIKE ? OR symbol LIKE ? OR name LIKE ?
    LIMIT 20
    """
    param = f"%{q}%"
    rows = await db.fetch_all(query, (param, param, param))
    return [dict(row) for row in rows]


@router.get("/{ts_code}/kline")
async def get_kline(
    ts_code: str,
    start: Optional[str] = None,
    end: Optional[str] = None,
) -> dict:
    sql = "SELECT trade_date, open, high, low, close, vol, amount FROM fact_stock_daily WHERE ts_code = ?"
    params: list[str] = [ts_code]

    if start:
        sql += " AND trade_date >= ?"
        params.append(start)
    if end:
        sql += " AND trade_date <= ?"
        params.append(end)

    sql += " ORDER BY trade_date ASC"
    rows = await db.fetch_all(sql, tuple(params))
    return {
        "ts_code": ts_code,
        "items": [dict(row) for row in rows],
    }


@router.get("/{ts_code}/timeline")
async def get_timeline(
    ts_code: str,
    start: Optional[str] = None,
    end: Optional[str] = None,
    types: Optional[str] = None,
) -> dict:
    sql = "SELECT event_date, event_type, event_subtype, title, score_rule, payload_json FROM fact_event_timeline WHERE ts_code = ?"
    params: list[str] = [ts_code]

    if start:
        sql += " AND event_date >= ?"
        params.append(start)
    if end:
        sql += " AND event_date <= ?"
        params.append(end)
    if types:
        type_list = types.split(",")
        placeholders = ",".join(["?"] * len(type_list))
        sql += f" AND event_type IN ({placeholders})"
        params.extend(type_list)

    sql += " ORDER BY event_date ASC"
    rows = await db.fetch_all(sql, tuple(params))

    items: list[dict] = []
    for row in rows:
        item = dict(row)
        if item.get("payload_json"):
            try:
                item["payload"] = json.loads(item["payload_json"])
            except json.JSONDecodeError:
                item["payload"] = {}
        items.append(item)

    return {
        "ts_code": ts_code,
        "items": items,
    }
