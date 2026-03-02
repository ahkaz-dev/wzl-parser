from __future__ import annotations

import argparse
import asyncio
from pathlib import Path

from wb_parser.exporters import export_catalogs
from wb_parser.service import parse_wildberries_catalog

DEFAULT_QUERY = "\u043f\u0430\u043b\u044c\u0442\u043e \u0438\u0437 \u043d\u0430\u0442\u0443\u0440\u0430\u043b\u044c\u043d\u043e\u0439 \u0448\u0435\u0440\u0441\u0442\u0438"


async def _run(args: argparse.Namespace) -> int:
    result = await parse_wildberries_catalog(
        query=args.query,
        max_pages=args.max_pages,
        per_page_limit=args.per_page_limit,
        use_playwright_fallback=args.playwright_fallback,
    )
    full_path, filtered_path, full_df, filtered_df = export_catalogs(result.products, Path(args.output_dir))
    stats = result.stats or {}

    print(f"Total products: {len(full_df)}")
    print(f"Filtered products: {len(filtered_df)}")
    print(
        "Stats: search={search} detail={detail} playwright={playwright} final={final}".format(
            search=stats.get("search_products", 0),
            detail=stats.get("detail_products", 0),
            playwright=stats.get("playwright_hits", 0),
            final=stats.get("final_products", 0),
        )
    )
    print(f"Full catalog: {full_path}")
    print(f"Filtered catalog: {filtered_path}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Wildberries catalog parser")
    parser.add_argument("--query", default=DEFAULT_QUERY, help="Search query")
    parser.add_argument("--max-pages", type=int, default=15, help="Maximum pages to parse")
    parser.add_argument("--per-page-limit", type=int, default=100, help="Cards to keep from each page")
    parser.add_argument("--output-dir", default="outputs", help="Directory for XLSX files")
    parser.add_argument("--playwright-fallback", action="store_true", help="Use browser fallback via Playwright")
    return parser


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()
    return asyncio.run(_run(args))
