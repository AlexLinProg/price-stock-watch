import tomllib
from dataclasses import dataclass, field
from pathlib import Path


class ConfigError(Exception):
    pass


@dataclass
class Source:
    type: str
    url: str
    timeout: float = 30


@dataclass
class Config:
    source: Source
    items: list[str]
    db_path: Path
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
    src = raw.get("source") or {}
    if not src.get("url"):
        raise ConfigError("в [source] не указан url")
    source = Source(
        type=str(src.get("type", "yml")).lower(),
        url=_resolve(src["url"], base_dir),
        timeout=float(src.get("timeout", 30)),
    )

    items = [str(i).strip() for i in (raw.get("watch") or {}).get("items", []) if str(i).strip()]
    if not items:
        raise ConfigError("в [watch] пустой список items, не за чем следить")

    db = (raw.get("storage") or {}).get("db", "watch.db")
    tg = raw.get("telegram") or {}
    return Config(
        source=source,
        items=items,
        db_path=Path(_resolve(db, base_dir)),
        telegram_token=str(tg.get("token", "")),
        telegram_chat_id=str(tg.get("chat_id", "")),
        base_dir=base_dir,
    )


def _resolve(value: str, base_dir: Path) -> str:
    # относительные пути считаем от папки с конфигом, а не от того, откуда запустили
    if value.startswith(("http://", "https://")):
        return value
    p = Path(value).expanduser()
    return str(p if p.is_absolute() else base_dir / p)
