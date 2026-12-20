from decimal import Decimal
from html import escape

from . import diff
from .diff import Change

CURRENCY = {"": "₽", "RUR": "₽", "RUB": "₽", "USD": "$", "EUR": "€", "KZT": "₸", "BYN": "Br"}


def money(value: Decimal | None, currency: str = "") -> str:
    if value is None:
        return "?"
    text = f"{value:,.2f}".replace(",", " ")
    if text.endswith(".00"):
        text = text[:-3]
    return f"{text} {CURRENCY.get(currency.upper(), currency)}"


def describe(ch: Change) -> str:
    item = ch.item
    if ch.kind == diff.BACK_IN_STOCK:
        line = "✅ снова в наличии"
        if item.qty is not None:
            line += f", {item.qty} шт."
        return line
    if ch.kind == diff.OUT_OF_STOCK:
        return "❌ закончился"
    if ch.kind in (diff.PRICE_DOWN, diff.PRICE_UP):
        icon = "📉" if ch.kind == diff.PRICE_DOWN else "📈"
        return (f"{icon} цена {money(ch.new, item.currency)}, была {money(ch.old, item.currency)} "
                f"({ch.percent:+.1f}%)")
    if ch.kind == diff.QTY:
        return f"📦 остаток {ch.new} шт., был {ch.old}"
    if ch.kind == diff.GONE:
        return "⚠️ пропал из фида"
    if ch.kind == diff.RETURNED:
        state = "в наличии" if item.available else "нет в наличии"
        return f"🔄 снова в фиде: {money(item.price, item.currency)}, {state}"
    return ch.kind


def format_message(changes: list[Change]) -> str:
    # группируем по товару, чтобы цена и наличие одного товара шли вместе
    by_item: dict[str, list[Change]] = {}
    for ch in changes:
        by_item.setdefault(ch.item.id, []).append(ch)

    blocks = []
    for group in by_item.values():
        item = group[0].item
        title = escape(item.name or item.id)
        if item.url:
            title = f'<a href="{escape(item.url, quote=True)}">{title}</a>'
        lines = [f"<b>{title}</b>"] + [describe(ch) for ch in group]
        blocks.append("\n".join(lines))

    header = f"Что поменялось (товаров: {len(by_item)})"
    return header + "\n\n" + "\n\n".join(blocks)
