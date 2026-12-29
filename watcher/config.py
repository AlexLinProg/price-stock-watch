import os
import re
import tomllib
from dataclasses import dataclass, field
from pathlib import Path


# больше 20 не надо: это не мониторинг всего каталога, а список того, что реально ждёшь
MAX_ITEMS = 20


class ConfigError(Exception):
    pass


@dataclass
class Source:
    type: str
    url: str
    timeout: float = 30
    fields: dict = field(default_factory=dict)
    delimiter: str = ","
    items_path: str = ""
    headers: dict = field(default_factory=dict)


@dataclass
class Config:
    source: Source
    items: list[str]
    db_path: Path
    min_price_change: float = 0
    telegram_token: str = ""
    telegram_chat_id: str = ""
    base_dir: Path = field(default_factory=Path.cwd)


def load_config(path: str | Path) -> Config:
    path = Path(path)
    if not path.exists():
        raise ConfigError(f"нет файла настроек {path}, скопируй config.example.toml в config.toml")
    with open(path, "rb") as f:
        raw = tomllib.load(f)

    base_dir = path.resolve().parent
    load_dotenv(base_dir / ".env")
    src = raw.get("source") or {}
    if not src.get("url"):
        raise ConfigError("в [source] не указан url")
    source = Source(
        type=str(src.get("type", "yml")).lower(),
        url=_resolve(src["url"], base_dir),
        timeout=float(src.get("timeout", 30)),
        fields={str(k): str(v) for k, v in (src.get("fields") or {}).items()},
        delimiter=str(src.get("delimiter", ",")),
        items_path=str(src.get("items_path", "")),
        headers={str(k): _expand_env(str(v)) for k, v in (src.get("headers") or {}).items()},
    )
    if source.type not in ("yml", "csv", "json"):
        raise ConfigError(f"не знаю тип источника {source.type!r}, есть yml, csv и json")

    items = []
    for i in (raw.get("watch") or {}).get("items", []):
        i = str(i).strip()
        if i and i not in items:
            items.append(i)
    if not items:
        raise ConfigError("в [watch] пустой список items, не за чем следить")
    if len(items) > MAX_ITEMS:
        raise ConfigError(f"в [watch] {len(items)} товаров, можно не больше {MAX_ITEMS}")

    try:
        min_change = float((raw.get("watch") or {}).get("min_price_change", 0))
    except (TypeError, ValueError):
        raise ConfigError("min_price_change должен быть числом, это проценты") from None
    if min_change < 0:
        raise ConfigError("min_price_change не может быть меньше нуля")

    db = (raw.get("storage") or {}).get("db", "watch.db")
    return Config(
        source=source,
        items=items,
        db_path=Path(_resolve(db, base_dir)),
        min_price_change=min_change,
        telegram_token=os.environ.get("TELEGRAM_BOT_TOKEN", "").strip(),
        telegram_chat_id=os.environ.get("TELEGRAM_CHAT_ID", "").strip(),
        base_dir=base_dir,
    )


def _expand_env(value: str) -> str:
    # ключи api в конфиге не пишем, а ссылаемся на .env: "Bearer ${SUPPLIER_API_KEY}"
    def repl(m):
        name = m.group(1)
        if name not in os.environ:
            raise ConfigError(f"в .env нет {name}, а он нужен в [source] headers")
        return os.environ[name]
    return re.sub(r"\$\{([A-Za-z_][A-Za-z0-9_]*)\}", repl, value)


def _resolve(value: str, base_dir: Path) -> str:
    # относительные пути считаем от папки с конфигом, а не от того, откуда запустили
    if value.startswith(("http://", "https://")):
        return value
    p = Path(value).expanduser()
    return str(p if p.is_absolute() else base_dir / p)


def load_dotenv(path: Path):
    """Простой разбор .env, чтобы не тянуть python-dotenv ради двух строк.
    То, что уже есть в окружении, не перетираем."""
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip().removeprefix("export ").strip()
        value = value.strip().strip('"').strip("'")
        os.environ.setdefault(key, value)
