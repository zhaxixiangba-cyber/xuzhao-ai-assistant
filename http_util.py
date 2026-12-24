"""Zero-dependency HTTP & .env helpers using Python standard library."""
from __future__ import annotations

import gzip
import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

DEFAULT_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/131.0.0.0 Safari/537.36"
    ),
    "Accept-Encoding": "gzip, deflate",
    "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
}


def load_dotenv(env_path: Path) -> None:
    """Load simple KEY=VALUE lines from .env without overriding existing env vars."""
    if not env_path.exists():
        return
    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in ("'", '"'):
            value = value[1:-1]
        if key and key not in os.environ:
            os.environ[key] = value


def _read_body(resp: Any) -> bytes:
    raw = resp.read()
    encoding = (resp.headers.get("Content-Encoding") or "").lower()
    if encoding == "gzip":
        return gzip.decompress(raw)
    return raw


def http_get(
    url: str,
    headers: dict[str, str] | None = None,
    params: dict[str, Any] | None = None,
    timeout: int = 15,
    retries: int = 2,
) -> bytes:
    """Perform an HTTP GET request with retry and gzip decoding."""
    if params:
        sep = "&" if "?" in url else "?"
        url = f"{url}{sep}{urllib.parse.urlencode(params)}"
    merged_headers = dict(DEFAULT_HEADERS)
    if headers:
        merged_headers.update(headers)

    last_err: Exception | None = None
    for attempt in range(retries + 1):
        try:
            req = urllib.request.Request(url, headers=merged_headers, method="GET")
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return _read_body(resp)
        except Exception as err:  # noqa: BLE001
            last_err = err
            if attempt < retries:
                time.sleep(0.8 * (attempt + 1))
    assert last_err is not None
    raise last_err


def http_get_json(
    url: str,
    headers: dict[str, str] | None = None,
    params: dict[str, Any] | None = None,
    timeout: int = 15,
    retries: int = 2,
) -> Any:
    raw = http_get(url, headers=headers, params=params, timeout=timeout, retries=retries)
    return json.loads(raw.decode("utf-8", errors="replace"))


def http_post_json(
    url: str,
    payload: dict[str, Any],
    headers: dict[str, str] | None = None,
    timeout: int = 60,
    retries: int = 2,
) -> Any:
    """Perform an HTTP POST with a JSON body and parse JSON response."""
    merged_headers = {
        "Content-Type": "application/json; charset=utf-8",
        "Accept": "application/json",
        "User-Agent": DEFAULT_HEADERS["User-Agent"],
    }
    if headers:
        merged_headers.update(headers)
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")

    last_err: Exception | None = None
    for attempt in range(retries + 1):
        try:
            req = urllib.request.Request(url, data=body, headers=merged_headers, method="POST")
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                raw = _read_body(resp)
                return json.loads(raw.decode("utf-8", errors="replace"))
        except urllib.error.HTTPError as err:
            err_body = err.read().decode("utf-8", errors="replace")[:500]
            last_err = RuntimeError(f"HTTP {err.code} from {url}: {err_body}")
            if err.code in (400, 401, 403, 404):
                raise last_err from err
            if attempt < retries:
                time.sleep(1.5 * (attempt + 1))
        except Exception as err:  # noqa: BLE001
            last_err = err
            if attempt < retries:
                time.sleep(1.5 * (attempt + 1))
    assert last_err is not None
    raise last_err
