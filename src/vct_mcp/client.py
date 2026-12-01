"""HTTP client for the AVMA Veterinary Clinical Trials Registry (veterinaryclinicaltrials.org).

The registry runs on the StudyPages (Yuzu Labs) gallery platform. Everything used here is the
same public, read-only JSON the site's own front end loads with GET requests:

* ``/avma/studies/search/json/``           full-text + filtered study search (cards)
* ``/avma/studies/searchcategories/json/``  category tree with counts
* ``/avma/studies/suggest/json/``           type-ahead suggestions
* ``/avma/studies/suggest-redirect/json/``  VCT code -> study page URL
* ``/s/<slug>/``                            study page; its JSON "islands" hold the record
"""

from __future__ import annotations

import asyncio
import time
from typing import Any

import httpx

from . import __version__

BASE_URL = "https://veterinaryclinicaltrials.org"
GALLERY = "avma"
USER_AGENT = f"veterinary-clinical-trials-mcp/{__version__} (+https://github.com/LaBiOmicS/veterinary-clinical-trials)"

# The whole registry is < 1,000 studies, so one request returns every card.
ALL_TAKE = 2000
CACHE_TTL = 3600.0


class RegistryError(RuntimeError):
    """Raised when the registry answers with an error or an unexpected payload."""


class _TTLCache:
    def __init__(self, ttl: float = CACHE_TTL, maxsize: int = 512) -> None:
        self.ttl = ttl
        self.maxsize = maxsize
        self._data: dict[Any, tuple[float, Any]] = {}

    def get(self, key: Any) -> Any | None:
        item = self._data.get(key)
        if item is None:
            return None
        ts, value = item
        if time.monotonic() - ts > self.ttl:
            self._data.pop(key, None)
            return None
        return value

    def set(self, key: Any, value: Any) -> None:
        if len(self._data) >= self.maxsize:
            oldest = min(self._data, key=lambda k: self._data[k][0])
            self._data.pop(oldest, None)
        self._data[key] = (time.monotonic(), value)


def _filter_params(filters: list[tuple[str, str, str]]) -> list[tuple[str, str]]:
    """Serialize filters the way the site's axios client does: search_filters[i][key]=value."""
    params: list[tuple[str, str]] = []
    for i, (kind, field, value) in enumerate(filters):
        params += [
            (f"search_filters[{i}][filter_kind]", kind),
            (f"search_filters[{i}][field_name]", field),
            (f"search_filters[{i}][filter_value]", value),
        ]
    return params


class RegistryClient:
    def __init__(self, base_url: str = BASE_URL, timeout: float = 30.0) -> None:
        self.base_url = base_url.rstrip("/")
        self._client = httpx.AsyncClient(
            base_url=self.base_url,
            timeout=timeout,
            follow_redirects=True,
            headers={"User-Agent": USER_AGENT, "Accept": "application/json, text/html;q=0.9"},
        )
        self._cache = _TTLCache()
        self._sem = asyncio.Semaphore(4)  # be polite to a small registry

    async def aclose(self) -> None:
        await self._client.aclose()

    async def _get(self, path: str, params: list[tuple[str, str]] | None = None, *, expect_json: bool = True) -> Any:
        key = (path, tuple(params or ()))
        cached = self._cache.get(key)
        if cached is not None:
            return cached
        async with self._sem:
            for attempt in range(3):
                try:
                    resp = await self._client.get(path, params=params)
                except httpx.TransportError as exc:
                    if attempt == 2:
                        raise RegistryError(f"network error contacting the registry: {exc}") from exc
                    await asyncio.sleep(1.5 * (attempt + 1))
                    continue
                if resp.status_code in (429, 502, 503, 504) and attempt < 2:
                    await asyncio.sleep(1.5 * (attempt + 1))
                    continue
                break
        if resp.status_code == 404:
            raise RegistryError(f"not found: {path}")
        if resp.status_code >= 400:
            raise RegistryError(f"registry returned HTTP {resp.status_code} for {path}")
        if expect_json:
            try:
                value = resp.json()
            except ValueError as exc:
                raise RegistryError(f"registry returned a non-JSON response for {path}") from exc
        else:
            value = resp.text
        self._cache.set(key, value)
        return value

    # ----------------------------------------------------------------- search API
    async def search(
        self,
        query: str = "",
        filters: list[tuple[str, str, str]] | None = None,
        sort_by: str | None = None,
        sort_direction: str | None = None,
        skip: int = 0,
        take: int = ALL_TAKE,
    ) -> dict[str, Any]:
        params: list[tuple[str, str]] = [("search", query or ""), ("skip", str(skip)), ("take", str(take))]
        if sort_by:
            params.append(("sort_by", sort_by))
        if sort_direction:
            params.append(("sort_direction", sort_direction))
        params += _filter_params(filters or [])
        data = await self._get(f"/{GALLERY}/studies/search/json/", params)
        if not isinstance(data, dict) or "studies" not in data:
            raise RegistryError("unexpected search payload from the registry")
        return data

    async def all_cards(self) -> list[dict[str, Any]]:
        """Every study card in the registry (cached for an hour)."""
        data = await self.search(take=ALL_TAKE)
        return data["studies"]

    async def categories(self) -> list[dict[str, Any]]:
        data = await self._get(f"/{GALLERY}/studies/searchcategories/json/")
        return data.get("search_categories", [])

    async def suggest(self, text: str) -> list[dict[str, Any]]:
        data = await self._get(f"/{GALLERY}/studies/suggest/json/", [("suggest_input", text)])
        return data.get("all_suggestions", [])

    async def resolve_vct_code(self, vct_code: str) -> str | None:
        data = await self._get(f"/{GALLERY}/studies/suggest-redirect/json/", [("vct_code", vct_code)])
        url = data.get("redirect") if isinstance(data, dict) else None
        return url or None

    async def study_page(self, url: str) -> str:
        path = httpx.URL(url).path if url.startswith("http") else url
        return await self._get(path, expect_json=False)
