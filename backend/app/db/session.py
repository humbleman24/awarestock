from pathlib import Path

import aiosqlite

DB_PATH = Path(__file__).resolve().parents[3] / "data" / "awarestock.db"


class Database:
    def __init__(self, db_path: str):
        self.db_path = db_path
        self._conn: aiosqlite.Connection | None = None

    async def connect(self) -> None:
        if not self._conn:
            self._conn = await aiosqlite.connect(self.db_path)
            self._conn.row_factory = aiosqlite.Row

    async def disconnect(self) -> None:
        if self._conn:
            await self._conn.close()
            self._conn = None

    async def fetch_all(self, query: str, params: tuple = ()) -> list[aiosqlite.Row]:
        if not self._conn:
            raise RuntimeError("Database connection is not initialized.")
        async with self._conn.execute(query, params) as cursor:
            return await cursor.fetchall()

    async def fetch_one(self, query: str, params: tuple = ()) -> aiosqlite.Row | None:
        if not self._conn:
            raise RuntimeError("Database connection is not initialized.")
        async with self._conn.execute(query, params) as cursor:
            return await cursor.fetchone()


db = Database(str(DB_PATH))
