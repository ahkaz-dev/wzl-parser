from __future__ import annotations

from collections import defaultdict

import httpx

from wb_parser.client import WildberriesClient
from wb_parser.models import CatalogProduct, ParseResult, Seller
from wb_parser.playwright_fallback import fetch_card_details_via_playwright, fetch_search_products_via_playwright


def _price_rub(card: dict) -> float:
    sizes = card.get("sizes") or []
    prices = []
    for size in sizes:
        price_block = size.get("price") if isinstance(size.get("price"), dict) else {}
        for key in ("total", "product", "basic", "priceU", "salePriceU"):
            price = price_block.get(key)
            if isinstance(price, int | float):
                prices.append(float(price) / 100 if float(price) > 1000 else float(price))
    if prices:
        return min(prices)

    for field in ("salePriceU", "priceU", "salePrice", "price"):
        value = card.get(field)
        if isinstance(value, int | float):
            return float(value) / 100 if float(value) > 1000 else float(value)
    return 0.0


def _image_urls(nm_id: int, media_count: int) -> list[str]:
    if media_count <= 0:
        return []
    vol = nm_id // 100000
    part = nm_id // 1000
    return [
        f"https://images.wbstatic.net/c516x688/new/{vol:04d}{part:05d}-{nm_id}/images/big/{i}.jpg"
        for i in range(1, media_count + 1)
    ]


def _extract_characteristics(card_json: dict, card: dict) -> tuple[dict[str, list[dict[str, str]]], str]:
    grouped: dict[str, list[dict[str, str]]] = defaultdict(list)
    country = ""

    options = (card_json.get("options") or card.get("options") or [])
    for option in options:
        group = option.get("name") or "Main"
        for item in option.get("options") or []:
            key = str(item.get("name") or "")
            value = str(item.get("value") or "")
            if key:
                grouped[group].append({"name": key, "value": value})
                key_norm = key.casefold()
                if (("страна" in key_norm) or ("country" in key_norm)) and not country:
                    country = value

    if not country:
        for entry in card_json.get("compositions") or []:
            if isinstance(entry, dict):
                text = str(entry.get("name") or "")
                text_norm = text.casefold()
                if ("росси" in text_norm) or ("russia" in text_norm):
                    country = text
                    break

    # Fallback fields from detail card when card.json has no options.
    if not grouped:
        fallback = []
        for key in ("brand", "entity", "entityColor", "material", "supplier", "supplierRating"):
            value = card.get(key)
            if value not in (None, "", []):
                fallback.append({"name": key, "value": str(value)})
        if fallback:
            grouped["fallback"] = fallback

    if not country:
        for field in ("country", "countryName", "productionCountry"):
            value = card.get(field)
            if isinstance(value, str) and value.strip():
                country = value.strip()
                break

    return dict(grouped), country


def _extract_sizes_and_stock(card: dict) -> tuple[list[str], int]:
    sizes: list[str] = []
    total_stock = 0

    for size in card.get("sizes") or []:
        label = size.get("name") or size.get("origName") or ""
        if label:
            sizes.append(str(label))
        for stock in size.get("stocks") or []:
            qty = stock.get("qty")
            if isinstance(qty, int):
                total_stock += qty

    unique_sizes = sorted({s for s in sizes if s})
    if total_stock <= 0:
        for key in ("totalQuantity", "quantity", "stock"):
            value = card.get(key)
            if isinstance(value, int):
                total_stock = value
                break
    return unique_sizes, total_stock


def _build_product(card: dict, card_json: dict) -> CatalogProduct:
    nm_id = int(card.get("id") or card.get("nmId") or 0)
    characteristics, country = _extract_characteristics(card_json, card)
    sizes, stock = _extract_sizes_and_stock(card)

    seller_id = card.get("supplierId")
    seller_name = str(card.get("supplier") or "")

    media_count = int(card.get("pics") or 0)
    image_urls = _image_urls(nm_id, media_count)

    return CatalogProduct(
        product_url=f"https://www.wildberries.ru/catalog/{nm_id}/detail.aspx",
        article=nm_id,
        name=str(card.get("name") or ""),
        price=_price_rub(card),
        description=str(card_json.get("description") or card.get("description") or card.get("entity") or ""),
        image_urls=image_urls,
        characteristics=characteristics,
        seller=Seller(
            id=seller_id if isinstance(seller_id, int) else None,
            name=seller_name,
            url=f"https://www.wildberries.ru/seller/{seller_id}" if seller_id else "",
        ),
        sizes=sizes,
        total_stock=stock,
        rating=float(card.get("reviewRating") or 0.0),
        reviews_count=int(card.get("feedbacks") or 0),
        country=country,
    )


async def parse_wildberries_catalog(
    query: str,
    max_pages: int = 20,
    per_page_limit: int = 100,
    use_playwright_fallback: bool = True,
) -> ParseResult:
    query = query.strip()
    if not query:
        raise ValueError("Search query must not be empty.")

    cards_map: dict[int, dict] = {}
    stats: dict[str, int] = {
        "search_products": 0,
        "detail_products": 0,
        "cards_for_enrichment": 0,
        "card_json_loaded": 0,
        "final_products": 0,
        "playwright_hits": 0,
    }

    async with WildberriesClient() as client:
        for page in range(1, max_pages + 1):
            products: list[dict] = []
            try:
                products = await client.search(query=query, page=page)
            except httpx.HTTPStatusError as exc:
                if exc.response.status_code != 429 or not use_playwright_fallback:
                    raise

            if not products and use_playwright_fallback:
                try:
                    products = await fetch_search_products_via_playwright(query=query, page=page)
                except Exception:
                    products = []
                stats["playwright_hits"] += len(products)

            if not products:
                break
            stats["search_products"] += len(products)

            ids = [int(item.get("id") or item.get("nmId") or 0) for item in products][:per_page_limit]
            ids = [x for x in ids if x > 0]
            if not ids:
                continue

            try:
                details = await client.load_cards(ids)
            except httpx.HTTPStatusError as exc:
                if exc.response.status_code == 429:
                    details = []
                else:
                    raise
            if not details and use_playwright_fallback:
                try:
                    details = await fetch_card_details_via_playwright(ids)
                except Exception:
                    details = []
                stats["playwright_hits"] += len(details)

            stats["detail_products"] += len(details)
            source_cards = details if details else products
            for card in source_cards:
                nm_id = int(card.get("id") or card.get("nmId") or 0)
                if nm_id > 0:
                    cards_map[nm_id] = card

        nm_ids = sorted(cards_map.keys())
        stats["cards_for_enrichment"] = len(nm_ids)
        card_json_map = await client.load_many_card_json(nm_ids)
        stats["card_json_loaded"] = sum(1 for x in card_json_map.values() if x)

    parsed = [_build_product(cards_map[nm], card_json_map.get(nm, {})) for nm in nm_ids]
    stats["final_products"] = len(parsed)
    return ParseResult(products=parsed, query=query, stats=stats)
