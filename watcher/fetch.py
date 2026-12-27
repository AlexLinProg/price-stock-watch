import urllib.request
from pathlib import Path

USER_AGENT = "price-stock-watch/0.1"


def read_source(location: str, timeout: float = 30, headers: dict | None = None) -> bytes:
    """Ссылка http(s) или путь к файлу, чтобы можно было гонять на локальном фиде."""
    if location.startswith(("http://", "https://")):
        req = urllib.request.Request(location, headers={"User-Agent": USER_AGENT, **(headers or {})})
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.read()
    return Path(location).expanduser().read_bytes()
