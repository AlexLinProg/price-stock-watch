import argparse
import sys

from .check import FeedError, run_check
from .config import ConfigError, load_config
from .fetch import FetchError
from .notify import ConsoleNotifier, NotifyError, TelegramNotifier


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


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="watcher", description="следит за ценами и остатками в фиде")
    parser.add_argument("-c", "--config", default="config.toml", help="файл настроек (по умолчанию config.toml)")
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("check", help="проверить фид и отправить изменения")
    p.add_argument("--dry-run", action="store_true", help="не слать в телеграм, а напечатать")
    p.set_defaults(func=cmd_check)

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
