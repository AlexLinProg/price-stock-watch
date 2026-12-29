from dataclasses import dataclass
from decimal import Decimal

from .feeds import Item
from .storage import Snapshot

PRICE_DOWN = "price_down"
PRICE_UP = "price_up"
BACK_IN_STOCK = "back_in_stock"
OUT_OF_STOCK = "out_of_stock"
QTY = "qty"
GONE = "gone"
RETURNED = "returned"


@dataclass(frozen=True)
class Change:
    kind: str
    item: Item
    old: object = None
    new: object = None

    @property
    def percent(self) -> Decimal | None:
        if self.kind in (PRICE_UP, PRICE_DOWN) and self.old:
            return (self.new - self.old) / self.old * 100
        return None


def small_move(old: Decimal | None, new: Decimal | None, min_percent: float) -> bool:
    """Цена сдвинулась, но меньше порога - о таком не пишем."""
    if not min_percent or old is None or new is None or old == new or not old:
        return False
    return abs((new - old) / old * 100) < Decimal(str(min_percent))


def compare(old: dict[str, Snapshot], current: dict[str, Item | None],
            min_percent: float = 0) -> list[Change]:
    changes = []
    for item_id, item in current.items():
        prev = old.get(item_id)
        if prev is None:
            # новый товар просто запоминаем, без уведомления
            continue
        if item is None:
            if prev.in_feed:
                changes.append(Change(GONE, prev.item))
            continue
        if not prev.in_feed:
            # вернулся в фид - пишем как есть сейчас, сравнивать с давним снимком смысла мало
            changes.append(Change(RETURNED, item))
            continue
        before = prev.item

        if not before.available and item.available:
            changes.append(Change(BACK_IN_STOCK, item))
        elif before.available and not item.available:
            changes.append(Change(OUT_OF_STOCK, item))

        if (before.price is not None and item.price is not None and before.price != item.price
                and not small_move(before.price, item.price, min_percent)):
            kind = PRICE_DOWN if item.price < before.price else PRICE_UP
            changes.append(Change(kind, item, before.price, item.price))

        if (before.available and item.available and before.qty is not None
                and item.qty is not None and before.qty != item.qty):
            changes.append(Change(QTY, item, before.qty, item.qty))
    return changes
