import json
import time
import urllib.error
import urllib.request
from decimal import Decimal
from html import escape

from . import diff
from .diff import Change

# у телеграма лимит 4096 символов, берём с запасом
MAX_LEN = 4000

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
        line = f"{icon} цена {money(ch.new, item.currency)}, была {money(ch.old, item.currency)}"
        if ch.percent is not None:
            line += f" ({ch.percent:+.1f}%)"
        return line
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


def split_message(text: str, limit: int = MAX_LEN) -> list[str]:
    """Режем по пустым строкам между товарами, чтобы не порвать html-теги посередине."""
    parts, cur = [], ""
    for block in text.split("\n\n"):
        while len(block) > limit:
            # один блок длиннее лимита - бывает разве что с очень длинным названием
            if cur:
                parts.append(cur)
                cur = ""
            parts.append(block[:limit])
            block = block[limit:]
        candidate = f"{cur}\n\n{block}" if cur else block
        if len(candidate) > limit:
            parts.append(cur)
            cur = block
        else:
            cur = candidate
    if cur:
        parts.append(cur)
    return parts


class NotifyError(Exception):
    pass


class ConsoleNotifier:
    """Для --dry-run и демо: просто печатает."""

    def send(self, text: str):
        print(text)
        print()


class TelegramNotifier:
    def __init__(self, token: str, chat_id: str, timeout: float = 20, retries: int = 3):
        self.token = token
        self.chat_id = chat_id
        self.timeout = timeout
        self.retries = retries
        self.sleep = time.sleep

    def send(self, text: str):
        for part in split_message(text):
            self._send(part)

    def _send(self, text: str):
        payload = {
            "chat_id": self.chat_id,
            "text": text,
            "parse_mode": "HTML",
            "disable_web_page_preview": True,
        }
        for attempt in range(1, self.retries + 1):
            try:
                answer = self._post(payload)
            except _Retry as r:
                if attempt == self.retries:
                    raise NotifyError(f"telegram так и не принял сообщение: {r.reason}") from None
                self.sleep(r.wait)
                continue
            if not answer.get("ok"):
                raise NotifyError(f"telegram не принял сообщение: {answer.get('description')}")
            return

    def _post(self, payload: dict) -> dict:
        req = urllib.request.Request(
            f"https://api.telegram.org/bot{self.token}/sendMessage",
            data=json.dumps(payload).encode(),
            headers={"Content-Type": "application/json"},
        )
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                return json.loads(resp.read())
        except urllib.error.HTTPError as e:
            # в тексте ошибки не должно быть ссылки с токеном, берём только ответ телеграма
            body = _tg_body(e)
            if e.code == 429:
                wait = (body.get("parameters") or {}).get("retry_after", 5)
                raise _Retry(min(float(wait), 60), "слишком часто шлём (429)") from None
            if e.code >= 500:
                raise _Retry(5, f"ошибка на стороне telegram ({e.code})") from None
            raise NotifyError(f"telegram ответил {e.code}: {body.get('description', '')}") from None
        except (urllib.error.URLError, TimeoutError, OSError) as e:
            raise _Retry(5, f"не достучался: {getattr(e, 'reason', e)}") from None


class _Retry(Exception):
    def __init__(self, wait: float, reason: str):
        self.wait = wait
        self.reason = reason


def _tg_body(err) -> dict:
    try:
        return json.loads(err.read())
    except Exception:
        return {}
