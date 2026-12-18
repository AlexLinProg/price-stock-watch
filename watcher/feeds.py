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


def parse_yml(data: bytes, wanted: set[str] | None = None) -> dict[str, Item]:
    """Фид в формате YML (Яндекс Маркет). wanted - какие id нужны, остальное пропускаем."""
    items = {}
    for _, el in ET.iterparse(io.BytesIO(data), events=("end",)):
        if el.tag != "offer":
            continue
        offer_id = (el.get("id") or "").strip()
        if offer_id and (wanted is None or offer_id in wanted):
            available = (el.get("available") or "true").strip().lower() != "false"
            items[offer_id] = Item(
                id=offer_id,
                name=_offer_name(el),
                price=parse_price(_text(el, "price")),
                available=available,
                url=_text(el, "url"),
                currency=_text(el, "currencyId"),
            )
        el.clear()
    return items
