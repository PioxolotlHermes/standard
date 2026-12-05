"""R11 `--external`: HEAD/GET every http(s) URL with a timeout and a JSON cache (nightly cron, never per-push CI)."""

import http.client
import json
import os
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from pathlib import Path
from urllib.parse import urljoin, urlsplit

TIMEOUT = 10.0
WORKERS = 8
FRESH = timedelta(days=7)  # a live URL is not asked again for a week; dead/unknown ones are re-asked every run
DEAD = frozenset({404, 410})  # definitely gone; other statuses (401/403/429/5xx) and timeouts are only warnings
HTTP_ERROR = 400
HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; pioxolotl-standard link check)"}
REDIRECTS = frozenset({301, 302, 303, 307, 308})
MAX_REDIRECTS = 5


def default_cache() -> Path:
    base = os.environ.get("XDG_CACHE_HOME") or str(Path.home() / ".cache")
    return Path(base) / "pioxolotl-standard" / "links.json"


def _request(url: str, method: str, timeout: float) -> int:
    """Final status after following up to MAX_REDIRECTS redirects (http.client: only http/https can be opened)."""
    status = 0
    for _ in range(MAX_REDIRECTS + 1):
        parts = urlsplit(url)
        if parts.scheme not in {"http", "https"} or not parts.hostname:
            raise ValueError(f"not an http(s) URL: {url}")
        kind = http.client.HTTPSConnection if parts.scheme == "https" else http.client.HTTPConnection
        conn = kind(parts.hostname, parts.port, timeout=timeout)
        try:
            conn.request(method, (parts.path or "/") + (f"?{parts.query}" if parts.query else ""), headers=HEADERS)
            resp = conn.getresponse()
            status, location = resp.status, resp.getheader("Location")
        finally:
            conn.close()
        if status not in REDIRECTS or not location:
            return status
        url = urljoin(url, location)
    return status


def probe(url: str, timeout: float) -> int | None:
    """Final HTTP status of `url` (HEAD, then GET when HEAD is refused), None when unreachable."""
    try:
        status = _request(url, "HEAD", timeout)
        if status >= HTTP_ERROR:
            status = _request(url, "GET", timeout)
        return status
    except OSError, ValueError, http.client.HTTPException:
        return None


def _load(cache: Path) -> dict[str, datetime]:
    """URL -> time it was last seen live; an unreadable cache or entry is simply dropped."""
    try:
        data = json.loads(cache.read_text(encoding="utf-8"))
    except OSError, ValueError:
        return {}
    out = {}
    for url, seen in data.items() if isinstance(data, dict) else ():
        try:
            out[str(url)] = datetime.fromisoformat(str(seen))
        except ValueError:
            continue
    return out


def check_urls(urls: set[str], cache: Path, timeout: float = TIMEOUT) -> dict[str, int | None]:
    """Status per URL; URLs found live within FRESH come from the cache (value 200)."""
    known = _load(cache)
    now = datetime.now(UTC)
    fresh = {u for u in urls if u in known and now - known[u] < FRESH}
    todo = sorted(urls - fresh)
    with ThreadPoolExecutor(max_workers=WORKERS) as pool:
        asked = dict(zip(todo, pool.map(lambda u: probe(u, timeout), todo), strict=True))
    for url, status in asked.items():
        if status is not None and status < HTTP_ERROR:
            known[url] = now
        else:
            known.pop(url, None)
    cache.parent.mkdir(parents=True, exist_ok=True)
    cache.write_text(
        json.dumps({u: t.isoformat() for u, t in known.items()}, indent=1, sort_keys=True) + "\n", encoding="utf-8"
    )
    return {**dict.fromkeys(fresh, 200), **asked}
