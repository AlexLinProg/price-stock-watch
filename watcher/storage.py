import sqlite3
from dataclasses import dataclass
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path

from .feeds import Item

SCHEMA = """
CREATE TABLE IF NOT EXISTS state (
    item_id TEXT PRIMARY KEY,
    name TEXT,
    price TEXT,
    available INTEGER,
    qty INTEGER,
    url TEXT,
    currency TEXT,
    in_feed INTEGER NOT NULL DEFAULT 1,
    updated_at TEXT
);
CREATE TABLE IF NOT EXISTS history (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    item_id TEXT NOT NULL,
    ts TEXT NOT NULL,
    price TEXT,
    available INTEGER,
    qty INTEGER,
    in_feed INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS history_item ON history(item_id, ts);
"""


@dataclass(frozen=True)
class Snapshot:
    """Последнее, что видели по товару. in_feed=False - в прошлый раз его не было в фиде."""
    item: Item
    in_feed: bool = True


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class Storage:
    def __init__(self, path: str | Path):
        self.db = sqlite3.connect(str(path))
        self.db.executescript(SCHEMA)

    def close(self):
        self.db.close()

    def load_state(self) -> dict[str, Snapshot]:
        rows = self.db.execute(
            "SELECT item_id, name, price, available, qty, url, currency, in_feed FROM state"
        ).fetchall()
        result = {}
        for item_id, name, price, available, qty, url, currency, in_feed in rows:
            item = Item(
                id=item_id,
                name=name or "",
                price=Decimal(price) if price is not None else None,
                available=bool(available),
                qty=qty,
                url=url or "",
                currency=currency or "",
            )
            result[item_id] = Snapshot(item, bool(in_feed))
        return result

    def save(self, current: dict[str, Item | None], ts: str | None = None):
        """current: id -> товар из фида, None если товара в фиде не нашли.
        В историю пишем только то, что поменялось."""
        ts = ts or now()
        old = self.load_state()
        with self.db:
            for item_id, item in current.items():
                prev = old.get(item_id)
                if item is None:
                    if prev is None or not prev.in_feed:
                        continue
                    self.db.execute(
                        "UPDATE state SET in_feed = 0, updated_at = ? WHERE item_id = ?", (ts, item_id)
                    )
                    self._history(item_id, ts, prev.item, in_feed=False)
                    continue

                if prev is None or not prev.in_feed or _values(prev.item) != _values(item):
                    self._history(item_id, ts, item, in_feed=True)
                self.db.execute(
                    """INSERT INTO state (item_id, name, price, available, qty, url, currency, in_feed, updated_at)
                       VALUES (?, ?, ?, ?, ?, ?, ?, 1, ?)
                       ON CONFLICT(item_id) DO UPDATE SET
                         name = excluded.name, price = excluded.price, available = excluded.available,
                         qty = excluded.qty, url = excluded.url, currency = excluded.currency,
                         in_feed = 1, updated_at = excluded.updated_at""",
                    (item_id, item.name, _price(item.price), int(item.available), item.qty,
                     item.url, item.currency, ts),
                )

    def _history(self, item_id: str, ts: str, item: Item, in_feed: bool):
        self.db.execute(
            "INSERT INTO history (item_id, ts, price, available, qty, in_feed) VALUES (?, ?, ?, ?, ?, ?)",
            (item_id, ts, _price(item.price), int(item.available), item.qty, int(in_feed)),
        )

    def history(self, item_id: str, limit: int = 20) -> list[tuple]:
        return self.db.execute(
            "SELECT ts, price, available, qty, in_feed FROM history WHERE item_id = ? ORDER BY id DESC LIMIT ?",
            (item_id, limit),
        ).fetchall()


def _price(value: Decimal | None) -> str | None:
    return str(value) if value is not None else None


def _values(item: Item) -> tuple:
    return item.price, item.available, item.qty
