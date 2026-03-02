from __future__ import annotations

import asyncio
import random
from typing import Any

import httpx
from tenacity import retry, retry_if_exception, stop_after_attempt, wait_random_exponential

SEARCH_URL = "https://search.wb.ru/exactmatch/ru/common/v13/search"
DETAIL_URL = "https://card.wb.ru/cards/v4/detail"
SEARCH_ENDPOINTS = [
    "https://search.wb.ru/exactmatch/ru/common/v13/search",
    "https://search.wb.ru/exactmatch/ru/common/v14/search",
    "https://search.wb.ru/exactmatch/ru/common/v15/search",
]
SEARCH_DESTS = ["-1257786", "-1029256", "-59202"]


def _retryable_http_error(exc: Exception) -> bool:
    if isinstance(exc, httpx.HTTPStatusError):
        code = exc.response.status_code
        return code == 429 or 500 <= code < 600
    return isinstance(exc, httpx.RequestError)


class WildberriesClient:
    def __init__(self, timeout: float = 30.0) -> None:
        self.timeout = timeout
        self._client: httpx.AsyncClient | None = None

    async def __aenter__(self) -> "WildberriesClient":
        self._client = httpx.AsyncClient(
            timeout=self.timeout,
            headers={
                "User-Agent": (
                    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                    "(KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36"
                ),
                "Accept": "application/json, text/plain, */*",
                "Accept-Language": "ru-RU,ru;q=0.9,en-US;q=0.8,en;q=0.7",
                "Referer": "https://www.wildberries.ru/",
            },
            follow_redirects=True,
        )
        return self

    async def __aexit__(self, *_: object) -> None:
        if self._client is not None:
            await self._client.aclose()

    @property
    def client(self) -> httpx.AsyncClient:
        if self._client is None:
            raise RuntimeError("WildberriesClient must be used in async context manager")
        return self._client

    @staticmethod
    def _extract_products(payload: dict[str, Any]) -> list[dict[str, Any]]:
        data = payload.get("data") if isinstance(payload.get("data"), dict) else {}
        if isinstance(data, dict):
            direct = data.get("products")
            if isinstance(direct, list):
                return direct
            catalog = data.get("catalog")
            if isinstance(catalog, dict) and isinstance(catalog.get("products"), list):
                return catalog.get("products") or []
        if isinstance(payload.get("products"), list):
            return payload.get("products") or []
        return []

    @retry(
        retry=retry_if_exception(_retryable_http_error),
        stop=stop_after_attempt(7),
        wait=wait_random_exponential(multiplier=0.8, max=25),
        reraise=True,
    )
    async def search(self, query: str, page: int) -> list[dict[str, Any]]:
        await asyncio.sleep(random.uniform(0.35, 0.9))

        param_variants: list[dict[str, Any]] = []
        for dest in SEARCH_DESTS:
            base = {
                "appType": 1,
                "curr": "rub",
                "dest": dest,
                "lang": "ru",
                "page": page,
                "query": query,
                "resultset": "catalog",
                "sort": "popular",
                "spp": 30,
            }
            param_variants.append(
                {
                    **base,
                    "ab_testing": "false",
                    "hide_dtype": "13;14",
                    "suppressSpellcheck": "false",
                }
            )
            param_variants.append({**base, "TestGroup": "no_test"})

        last_retryable_exc: httpx.HTTPStatusError | None = None
        for url in SEARCH_ENDPOINTS:
            for params in param_variants:
                response = await self.client.get(url, params=params)
                if response.status_code == 429 or 500 <= response.status_code < 600:
                    last_retryable_exc = httpx.HTTPStatusError(
                        f"Retryable status from {url}: {response.status_code}",
                        request=response.request,
                        response=response,
                    )
                    continue
                if 400 <= response.status_code < 500:
                    continue
                payload = response.json()
                products = self._extract_products(payload if isinstance(payload, dict) else {})
                if products:
                    return products
        if last_retryable_exc is not None:
            raise last_retryable_exc
        return []

    @retry(
        retry=retry_if_exception(_retryable_http_error),
        stop=stop_after_attempt(7),
        wait=wait_random_exponential(multiplier=0.8, max=25),
        reraise=True,
    )
    async def load_cards(self, nm_ids: list[int]) -> list[dict[str, Any]]:
        if not nm_ids:
            return []
        await asyncio.sleep(random.uniform(0.2, 0.6))
        params = {
            "appType": 1,
            "curr": "rub",
            "dest": "-1257786",
            "lang": "ru",
            "nm": ";".join(str(x) for x in nm_ids),
            "spp": 30,
        }
        response = await self.client.get(DETAIL_URL, params=params)
        response.raise_for_status()
        payload = response.json()
        return payload.get("data", {}).get("products", []) or []

    @retry(
        retry=retry_if_exception(_retryable_http_error),
        stop=stop_after_attempt(6),
        wait=wait_random_exponential(multiplier=0.6, max=20),
        reraise=True,
    )
    async def load_card_json(self, nm_id: int) -> dict[str, Any]:
        vol = nm_id // 100000
        part = nm_id // 1000
        for basket_id in self._candidate_basket_hosts(nm_id):
            url = f"https://basket-{basket_id:02d}.wbbasket.ru/vol{vol}/part{part}/{nm_id}/info/ru/card.json"
            response = await self.client.get(url)
            if response.status_code == 404:
                continue
            response.raise_for_status()
            return response.json()
        return {}

    async def load_many_card_json(self, nm_ids: list[int], concurrency: int = 15) -> dict[int, dict[str, Any]]:
        limiter = asyncio.Semaphore(concurrency)
        output: dict[int, dict[str, Any]] = {}

        async def one(nm_id: int) -> None:
            async with limiter:
                try:
                    output[nm_id] = await self.load_card_json(nm_id)
                except httpx.HTTPError:
                    output[nm_id] = {}

        await asyncio.gather(*(one(nm) for nm in nm_ids))
        return output

    @staticmethod
    def _basket_host(nm_id: int) -> int:
        if nm_id < 14400000:
            return 1
        if nm_id < 28800000:
            return 2
        if nm_id < 43200000:
            return 3
        if nm_id < 72000000:
            return 4
        if nm_id < 100800000:
            return 5
        if nm_id < 106200000:
            return 6
        if nm_id < 111600000:
            return 7
        if nm_id < 117000000:
            return 8
        if nm_id < 131400000:
            return 9
        if nm_id < 160200000:
            return 10
        if nm_id < 165600000:
            return 11
        if nm_id < 191000000:
            return 12
        if nm_id < 218000000:
            return 13
        if nm_id < 240000000:
            return 14
        if nm_id < 262000000:
            return 15
        return 16

    @classmethod
    def _candidate_basket_hosts(cls, nm_id: int) -> list[int]:
        primary = cls._basket_host(nm_id)
        hosts = [primary]
        for delta in (-1, 1, -2, 2):
            candidate = primary + delta
            if 1 <= candidate <= 30 and candidate not in hosts:
                hosts.append(candidate)
        for candidate in range(1, 31):
            if candidate not in hosts:
                hosts.append(candidate)
        return hosts
