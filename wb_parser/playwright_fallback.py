from __future__ import annotations

import asyncio
from typing import Any


def _fetch_search_products_via_playwright_sync(query: str, page: int) -> list[dict[str, Any]]:
    try:
        from playwright.sync_api import sync_playwright
    except Exception as exc:
        raise RuntimeError(
            "Playwright is not installed. Install with: pip install playwright && playwright install chromium"
        ) from exc

    api_script = r"""
    async ({query, page}) => {
      const endpoints = [
        'https://search.wb.ru/exactmatch/ru/common/v13/search',
        'https://search.wb.ru/exactmatch/ru/common/v14/search',
        'https://search.wb.ru/exactmatch/ru/common/v15/search',
      ];
      const dests = ['-1257786', '-1029256', '-59202'];

      const extract = (payload) => {
        if (!payload || typeof payload !== 'object') return [];
        if (Array.isArray(payload.products)) return payload.products;
        const data = payload.data && typeof payload.data === 'object' ? payload.data : null;
        if (!data) return [];
        if (Array.isArray(data.products)) return data.products;
        if (data.catalog && Array.isArray(data.catalog.products)) return data.catalog.products;
        return [];
      };

      for (const endpoint of endpoints) {
        for (const dest of dests) {
          const variants = [
            {
              ab_testing: 'false', appType: '1', curr: 'rub', dest, hide_dtype: '13;14', lang: 'ru',
              page: String(page), query, resultset: 'catalog', sort: 'popular', spp: '30', suppressSpellcheck: 'false'
            },
            {
              TestGroup: 'no_test', appType: '1', curr: 'rub', dest, lang: 'ru',
              page: String(page), query, resultset: 'catalog', sort: 'popular', spp: '30'
            }
          ];

          for (const paramsObj of variants) {
            const params = new URLSearchParams(paramsObj).toString();
            const url = `${endpoint}?${params}`;
            try {
              const response = await fetch(url, {
                method: 'GET',
                credentials: 'include',
                headers: { 'accept': 'application/json, text/plain, */*' },
              });
              if (!response.ok) continue;
              const payload = await response.json();
              const products = extract(payload);
              if (products.length > 0) return products;
            } catch (_) {}
          }
        }
      }
      return [];
    }
    """

    dom_script = r"""
    ({ maxItems }) => {
      const out = [];
      const seen = new Set();
      const links = Array.from(document.querySelectorAll('a[href*="/catalog/"][href*="/detail.aspx"]'));
      for (const a of links) {
        const href = a.getAttribute('href') || '';
        const m = href.match(/\/catalog\/(\d+)\/detail\.aspx/);
        if (!m) continue;
        const nmId = Number(m[1]);
        if (!Number.isFinite(nmId) || seen.has(nmId)) continue;
        seen.add(nmId);
        const name = (a.getAttribute('aria-label') || a.textContent || '').trim();
        out.push({ id: nmId, nmId, name });
        if (out.length >= maxItems) break;
      }
      return out;
    }
    """

    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True)
        context = browser.new_context(locale="ru-RU")
        tab = context.new_page()
        try:
            tab.goto("https://www.wildberries.ru/", wait_until="domcontentloaded", timeout=45000)
            result = tab.evaluate(api_script, {"query": query, "page": page})
            if isinstance(result, list) and result:
                return result

            search_url = f"https://www.wildberries.ru/catalog/0/search.aspx?search={query}&page={page}"
            tab.goto(search_url, wait_until="networkidle", timeout=60000)
            tab.wait_for_timeout(2500)
            dom_result = tab.evaluate(dom_script, {"maxItems": 200})
            return dom_result if isinstance(dom_result, list) else []
        finally:
            context.close()
            browser.close()


def _fetch_card_details_via_playwright_sync(nm_ids: list[int]) -> list[dict[str, Any]]:
    if not nm_ids:
        return []

    try:
        from playwright.sync_api import sync_playwright
    except Exception as exc:
        raise RuntimeError(
            "Playwright is not installed. Install with: pip install playwright && playwright install chromium"
        ) from exc

    script = r"""
    async ({ ids }) => {
      const chunks = [];
      for (let i = 0; i < ids.length; i += 100) chunks.push(ids.slice(i, i + 100));
      const out = [];
      for (const chunk of chunks) {
        const params = new URLSearchParams({
          appType: '1',
          curr: 'rub',
          dest: '-1257786',
          lang: 'ru',
          nm: chunk.join(';'),
          spp: '30'
        });
        const url = `https://card.wb.ru/cards/v4/detail?${params.toString()}`;
        try {
          const response = await fetch(url, {
            method: 'GET',
            credentials: 'include',
            headers: { 'accept': 'application/json, text/plain, */*' },
          });
          if (!response.ok) continue;
          const payload = await response.json();
          const products = payload?.data?.products;
          if (Array.isArray(products)) out.push(...products);
        } catch (_) {}
      }
      return out;
    }
    """

    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True)
        context = browser.new_context(locale="ru-RU")
        tab = context.new_page()
        try:
            tab.goto("https://www.wildberries.ru/", wait_until="domcontentloaded", timeout=45000)
            result = tab.evaluate(script, {"ids": nm_ids})
            return result if isinstance(result, list) else []
        finally:
            context.close()
            browser.close()


async def fetch_search_products_via_playwright(query: str, page: int) -> list[dict[str, Any]]:
    return await asyncio.to_thread(_fetch_search_products_via_playwright_sync, query, page)


async def fetch_card_details_via_playwright(nm_ids: list[int]) -> list[dict[str, Any]]:
    return await asyncio.to_thread(_fetch_card_details_via_playwright_sync, nm_ids)
