"""Polite, cached HTTP access to the external source of phase 8 (ROR).

* Every response is cached on disk under ``<data>/enrich/cache/<source>/<sha256>.json`` with the request and
  the UTC retrieval time, so re-runs work offline and the retrieval date can be declared.
* One request at a time, with a minimum interval and retries with ``Retry-After`` on 429/5xx.
* A contact e-mail is sent only if the user sets ``VCT_CONTACT_EMAIL``; it never enters the cache.
"""

from __future__ import annotations

import datetime as dt
import hashlib
import json
import os
import time
from pathlib import Path
from typing import Any

import httpx

from vct_mcp import snapshot as snap
from vct_sciento import __version__

USER_AGENT = f"vct-sciento/{__version__} (+https://github.com/LaBiOmicS/veterinary-clinical-trials)"
SECRET_PARAMS = {"email", "mailto"}

SOURCES = {
    "ror": {"base": "https://api.ror.org/v2", "interval": 0.5},
}


class SourceError(RuntimeError):
    """The external source failed after retries (or the daily budget is exhausted)."""


def cache_root(root: Path | None = None) -> Path:
    return (root or snap.data_dir()) / "enrich" / "cache"


def _secrets(source: str) -> dict[str, str]:
    return {"email": os.environ["VCT_CONTACT_EMAIL"]} if os.environ.get("VCT_CONTACT_EMAIL") else {}


class Fetcher:
    def __init__(self, source: str, root: Path | None = None, offline: bool = False) -> None:
        self.source = source
        self.base = SOURCES[source]["base"]
        self.interval = SOURCES[source]["interval"]
        self.dir = cache_root(root) / source
        self.offline = offline
        self._last = 0.0
        self._client: httpx.Client | None = None
        self.stats = {"cached": 0, "fetched": 0}

    def _key(self, path: str, params: dict[str, Any]) -> str:
        public = sorted((k, str(v)) for k, v in params.items() if k not in SECRET_PARAMS)
        return hashlib.sha256(json.dumps([path, public]).encode()).hexdigest()

    def get(self, path: str, params: dict[str, Any] | None = None, kind: str = "json") -> dict[str, Any]:
        """Cached GET. Returns {"body": parsed JSON or text, "retrieved_utc": ..., "cached": bool}."""
        params = dict(params or {})
        key = self._key(path, params)
        f = self.dir / key[:2] / f"{key}.json"
        if f.exists():
            self.stats["cached"] += 1
            rec = json.loads(f.read_text(encoding="utf-8"))
            return {"body": rec["body"], "retrieved_utc": rec["retrieved_utc"], "cached": True}
        if self.offline:
            raise SourceError(f"{self.source}: not in cache and offline mode is on ({path})")
        body = self._fetch(path, params, kind)
        rec = {"source": self.source, "path": path,
               "params": {k: v for k, v in params.items() if k not in SECRET_PARAMS},
               "retrieved_utc": dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat(), "body": body}
        f.parent.mkdir(parents=True, exist_ok=True)
        tmp = f.with_suffix(".tmp")
        tmp.write_text(json.dumps(rec, ensure_ascii=False), encoding="utf-8")
        tmp.replace(f)
        self.stats["fetched"] += 1
        return {"body": body, "retrieved_utc": rec["retrieved_utc"], "cached": False}

    def _fetch(self, path: str, params: dict[str, Any], kind: str) -> Any:
        if self._client is None:
            self._client = httpx.Client(timeout=60, headers={"User-Agent": USER_AGENT}, follow_redirects=True)
        full = {**params, **_secrets(self.source)}
        last_err = ""
        for attempt in range(6):
            wait = self.interval - (time.monotonic() - self._last)
            if wait > 0:
                time.sleep(wait)
            self._last = time.monotonic()
            try:
                r = self._client.get(f"{self.base}{path}", params=full)
            except httpx.TransportError as exc:
                last_err = f"{type(exc).__name__}"
                time.sleep(2 ** attempt)
                continue
            if r.status_code == 200:
                return r.json() if kind == "json" else r.text
            if r.status_code == 404:
                return None
            last_err = f"HTTP {r.status_code}"
            if r.status_code in (429, 500, 502, 503, 504):
                ra = r.headers.get("Retry-After")
                time.sleep(min(float(ra), 120) if ra and ra.replace(".", "").isdigit() else 2 ** attempt)
                continue
            break
        raise SourceError(f"{self.source}: {last_err} for {path}")

    def close(self) -> None:
        if self._client:
            self._client.close()
            self._client = None
