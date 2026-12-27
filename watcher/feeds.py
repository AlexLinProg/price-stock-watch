import csv
import io
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation


@dataclass(frozen=True)
class Item:
    id: str
    name: str
    price: Decimal | None
    available: bool
    qty: int | None = None
    url: str = ""
    currency: str = ""


def parse_price(value) -> Decimal | None:
    if value is None:
        return None
    text = str(value).strip().replace(" ", "").replace("\xa0", "").replace(",", ".")
    if not text:
        return None
    try:
        return Decimal(text)
    except InvalidOperation:
        return None


def parse_qty(value) -> int | None:
    if value is None:
        return None
    text = str(value).strip().replace(" ", "")
    if not text:
        return None
    try:
        return int(float(text.replace(",", ".")))
    except ValueError:
        return None


def _text(offer, tag) -> str:
    el = offer.find(tag)
    return (el.text or "").strip() if el is not None else ""


def _offer_name(offer) -> str:
    name = _text(offer, "name")
    if name:
        return name
    # у vendor.model названия нет, собираем сами
    parts = [_text(offer, "typePrefix"), _text(offer, "vendor"), _text(offer, "model")]
    return " ".join(p for p in parts if p)


def _offer_qty(offer) -> int | None:
    qty = parse_qty(_text(offer, "count") or None)
    if qty is not None:
        return qty
    # старый вариант: остатки по точкам в <outlets>
    outlets = offer.find("outlets")
    if outlets is None:
        return None
    counts = [parse_qty(o.get("instock")) for o in outlets.findall("outlet")]
    counts = [c for c in counts if c is not None]
    return sum(counts) if counts else None


def parse_yml(data: bytes, wanted: set[str] | None = None) -> dict[str, Item]:
    """Фид в формате YML (Яндекс Маркет). wanted - какие id нужны, остальное пропускаем."""
    items = {}
    for _, el in ET.iterparse(io.BytesIO(data), events=("end",)):
        if el.tag != "offer":
            continue
        offer_id = (el.get("id") or "").strip()
        if offer_id and (wanted is None or offer_id in wanted):
            available = (el.get("available") or "true").strip().lower() != "false"
            qty = _offer_qty(el)
            if qty is not None and qty <= 0:
                available = False
            items[offer_id] = Item(
                id=offer_id,
                name=_offer_name(el),
                price=parse_price(_text(el, "price")),
                available=available,
                qty=qty,
                url=_text(el, "url"),
                currency=_text(el, "currencyId"),
            )
        el.clear()
    return items


DEFAULT_FIELDS = {
    "id": "id",
    "name": "name",
    "price": "price",
    "qty": "qty",
    "available": "available",
    "url": "url",
    "currency": "currency",
}

NO = {"0", "false", "no", "нет", "n", "-", "нет в наличии", "out of stock", "outofstock"}


def parse_available(value, qty: int | None) -> bool:
    if value is None or str(value).strip() == "":
        # колонки наличия нет - смотрим на остаток
        return qty is None or qty > 0
    return str(value).strip().lower() not in NO


def make_item(row: dict, fields: dict) -> Item | None:
    """row - строка csv или объект из json, fields - какое поле у поставщика как называется."""
    f = {**DEFAULT_FIELDS, **fields}
    item_id = str(row.get(f["id"]) or "").strip()
    if not item_id:
        return None
    qty = parse_qty(row.get(f["qty"]))
    available = parse_available(row.get(f["available"]), qty)
    if qty is not None and qty <= 0:
        available = False
    return Item(
        id=item_id,
        name=str(row.get(f["name"]) or "").strip(),
        price=parse_price(row.get(f["price"])),
        available=available,
        qty=qty,
        url=str(row.get(f["url"]) or "").strip(),
        currency=str(row.get(f["currency"]) or "").strip(),
    )


def parse_csv(data: bytes, fields: dict | None = None, wanted: set[str] | None = None,
              delimiter: str = ",") -> dict[str, Item]:
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        # выгрузки из 1С и старых складских программ часто в windows-1251
        text = data.decode("cp1251")
    reader = csv.DictReader(io.StringIO(text), delimiter=delimiter)
    items = {}
    for row in reader:
        item = make_item(row, fields or {})
        if item and (wanted is None or item.id in wanted):
            items[item.id] = item
    return items
