import argparse
import sys
import tempfile
from dataclasses import replace
from datetime import datetime
from decimal import Decimal
from pathlib import Path

from .check import FeedError, run_check
from .config import ConfigError, load_config
from .fetch import FetchError
from .notify import ConsoleNotifier, NotifyError, TelegramNotifier, money
from .storage import Storage


def cmd_check(args) -> int:
    cfg = load_config(args.config)
    if args.dry_run:
        notifier = ConsoleNotifier()
    else:
        if not cfg.telegram_token or not cfg.telegram_chat_id:
            raise ConfigError("нет TELEGRAM_BOT_TOKEN или TELEGRAM_CHAT_ID в .env (или запусти с --dry-run)")
        notifier = TelegramNotifier(cfg.telegram_token, cfg.telegram_chat_id)

    result = run_check(cfg, notifier)
    if result.missing:
        print(f"в фиде не нашёл: {', '.join(result.missing)}", file=sys.stderr)
    if result.first_run:
        print(f"первый запуск, запомнил товары ({len(cfg.items)}), дальше пишу только об изменениях")
    elif not result.changes:
        print("изменений нет")
    else:
        print(f"изменений: {len(result.changes)}")
    return 0


def _local_time(ts: str) -> str:
    return datetime.fromisoformat(ts).astimezone().strftime("%d.%m.%Y %H:%M")


def _stock(available, qty) -> str:
    if not available:
        return "нет в наличии"
    return f"в наличии, {qty} шт." if qty is not None else "в наличии"


def cmd_items(args) -> int:
    cfg = load_config(args.config)
    store = Storage(cfg.db_path)
    try:
        state = store.load_state()
    finally:
        store.close()
    for item_id in cfg.items:
        snap = state.get(item_id)
        if snap is None:
            print(f"{item_id}: ещё не видел в фиде")
            continue
        item = snap.item
        line = f"{item_id}: {item.name} - {money(item.price, item.currency)}, {_stock(item.available, item.qty)}"
        if not snap.in_feed:
            line += " (сейчас нет в фиде)"
        print(line)
    return 0


def cmd_history(args) -> int:
    cfg = load_config(args.config)
    store = Storage(cfg.db_path)
    try:
        rows = store.history(args.item_id, args.limit)
        currency = store.load_state().get(args.item_id)
    finally:
        store.close()
    if not rows:
        print(f"по {args.item_id} истории нет")
        return 0
    cur = currency.item.currency if currency else ""
    for ts, price, available, qty, in_feed in rows:
        if not in_feed:
            print(f"{_local_time(ts)}  пропал из фида")
            continue
        price = Decimal(price) if price is not None else None
        print(f"{_local_time(ts)}  {money(price, cur)}  {_stock(available, qty)}")
    return 0


DEMO_DIR = Path(__file__).resolve().parent.parent / "demo"


def cmd_demo(args) -> int:
    """Прогоняет три версии тестового фида подряд, как будто прошло три дня. Телеграм не нужен."""
    cfg = load_config(DEMO_DIR / "config.toml")
    days = sorted(DEMO_DIR.glob("day*.xml"))
    with tempfile.TemporaryDirectory() as tmp:
        cfg = replace(cfg, db_path=Path(tmp) / "demo.db")
        for n, path in enumerate(days, 1):
            print(f"== день {n} ({path.name}) ==")
            result = run_check(cfg, ConsoleNotifier(), data=path.read_bytes())
            if result.first_run:
                print(f"первый запуск, запомнил товары ({len(cfg.items)})\n")
            elif not result.changes:
                print("изменений нет\n")
    print(f"порог по цене в демо {cfg.min_price_change:g}%, поэтому воронка за 1 490 и сироп за 655 прошли молча")
    return 0


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="watcher", description="следит за ценами и остатками в фиде")
    parser.add_argument("-c", "--config", default="config.toml", help="файл настроек (по умолчанию config.toml)")
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("check", help="проверить фид и отправить изменения")
    p.add_argument("--dry-run", action="store_true", help="не слать в телеграм, а напечатать")
    p.set_defaults(func=cmd_check)

    p = sub.add_parser("items", help="что сейчас известно по каждому товару")
    p.set_defaults(func=cmd_items)

    p = sub.add_parser("history", help="история цены и остатка товара")
    p.add_argument("item_id")
    p.add_argument("-n", "--limit", type=int, default=20, help="сколько последних записей (20)")
    p.set_defaults(func=cmd_history)

    p = sub.add_parser("demo", help="показать, как это работает, на тестовом фиде")
    p.set_defaults(func=cmd_demo)

    args = parser.parse_args(argv)
    try:
        return args.func(args)
    except ConfigError as e:
        print(f"ошибка в настройках: {e}", file=sys.stderr)
        return 2
    except (FetchError, FeedError) as e:
        # прошлый снимок не трогаем, в следующий раз попробуем снова
        print(f"фид не получил: {e}", file=sys.stderr)
        return 1
    except NotifyError as e:
        print(f"не отправил уведомление: {e}", file=sys.stderr)
        return 1
