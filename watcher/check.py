import json
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field

from .config import Config, Source
from .diff import Change, compare
from .feeds import Item, parse_csv, parse_json, parse_yml
from .fetch import read_source
from .notify import format_message
from .storage import Storage


class FeedError(Exception):
    pass


@dataclass
class Result:
    changes: list[Change] = field(default_factory=list)
    first_run: bool = False
    missing: list[str] = field(default_factory=list)


def parse_feed(source: Source, data: bytes, wanted: set[str]) -> dict[str, Item]:
    try:
        return _parse(source, data, wanted)
    except ET.ParseError as e:
        raise FeedError(f"битый xml в фиде: {e}") from None
    except json.JSONDecodeError as e:
        raise FeedError(f"в ответе не json: {e}") from None
    except (ValueError, UnicodeDecodeError) as e:
        raise FeedError(f"не разобрал фид: {e}") from None


def _parse(source: Source, data: bytes, wanted: set[str]) -> dict[str, Item]:
    if source.type == "json":
        return parse_json(data, source.fields, wanted, source.items_path)
    if source.type == "csv":
        return parse_csv(data, source.fields, wanted, source.delimiter)
    return parse_yml(data, wanted)


def run_check(cfg: Config, notifier, data: bytes | None = None) -> Result:
    """Одна проверка: скачать фид, сравнить с прошлым разом, если есть изменения - отправить."""
    if data is None:
        data = read_source(cfg.source.url, timeout=cfg.source.timeout, headers=cfg.source.headers)
    found = parse_feed(cfg.source, data, set(cfg.items))
    current = {item_id: found.get(item_id) for item_id in cfg.items}

    store = Storage(cfg.db_path)
    try:
        old = store.load_state()
        result = Result(
            changes=compare(old, current),
            first_run=not old,
            missing=[i for i, item in current.items() if item is None],
        )
        if result.changes:
            notifier.send(format_message(result.changes))
        # сохраняем после отправки: если телеграм упал, в следующий раз изменения найдутся снова
        store.save(current)
    finally:
        store.close()
    return result
