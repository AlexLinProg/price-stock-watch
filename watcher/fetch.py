import socket
import urllib.error
import urllib.request
from pathlib import Path

USER_AGENT = "price-stock-watch/0.1"
# фид на пару десятков тысяч товаров весит мегабайты, 100 МБ - явно что-то не то
MAX_BYTES = 100 * 1024 * 1024


class FetchError(Exception):
    pass


def read_source(location: str, timeout: float = 30, headers: dict | None = None) -> bytes:
    """Ссылка http(s) или путь к файлу, чтобы можно было гонять на локальном фиде."""
    if location.startswith(("http://", "https://")):
        return _download(location, timeout, headers or {})
    path = Path(location).expanduser()
    try:
        if path.stat().st_size > MAX_BYTES:
            raise FetchError(f"файл {path} больше {MAX_BYTES // 1024 // 1024} МБ")
        return path.read_bytes()
    except OSError as e:
        raise FetchError(f"не смог прочитать {path}: {e.strerror or e}") from None


def _download(url: str, timeout: float, headers: dict) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, **headers})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            data = resp.read(MAX_BYTES + 1)
    except urllib.error.HTTPError as e:
        raise FetchError(f"поставщик ответил {e.code} {e.reason}") from None
    except urllib.error.URLError as e:
        raise FetchError(f"не достучался до поставщика: {e.reason}") from None
    except (socket.timeout, TimeoutError):
        raise FetchError(f"поставщик не ответил за {timeout:g} с") from None
    except OSError as e:
        raise FetchError(f"обрыв при загрузке фида: {e}") from None
    if len(data) > MAX_BYTES:
        raise FetchError(f"фид больше {MAX_BYTES // 1024 // 1024} МБ, что-то не то")
    return data
