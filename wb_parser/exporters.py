from __future__ import annotations

import json
from pathlib import Path

import pandas as pd
from openpyxl.utils import get_column_letter

from wb_parser.models import CatalogProduct

FULL_COLUMNS = [
    "product_url",
    "article",
    "name",
    "price",
    "description",
    "image_urls",
    "characteristics_json",
    "seller_name",
    "seller_url",
    "sizes",
    "stock",
    "rating",
    "reviews_count",
    "production_country",
]


def products_to_dataframe(products: list[CatalogProduct]) -> pd.DataFrame:
    rows = []
    for product in products:
        rows.append(
            {
                "product_url": product.product_url,
                "article": product.article,
                "name": product.name,
                "price": product.price,
                "description": product.description,
                "image_urls": ", ".join(product.image_urls),
                "characteristics_json": json.dumps(product.characteristics, ensure_ascii=False),
                "seller_name": product.seller.name,
                "seller_url": product.seller.url,
                "sizes": ", ".join(product.sizes),
                "stock": product.total_stock,
                "rating": product.rating,
                "reviews_count": product.reviews_count,
                "production_country": product.country,
            }
        )

    frame = pd.DataFrame(rows, columns=FULL_COLUMNS)
    if frame.empty:
        return frame

    frame["price"] = frame["price"].round(2)
    frame["rating"] = frame["rating"].round(2)
    return frame.sort_values(by=["rating", "reviews_count"], ascending=[False, False])


def filter_products(products: list[CatalogProduct]) -> list[CatalogProduct]:
    filtered: list[CatalogProduct] = []
    for product in products:
        country_norm = product.country.strip().casefold()
        is_russia = ("russia" in country_norm) or ("\u0440\u043e\u0441\u0441\u0438" in country_norm)
        if product.rating >= 4.5 and product.price <= 10000 and is_russia:
            filtered.append(product)
    return filtered


def save_xlsx(frame: pd.DataFrame, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with pd.ExcelWriter(path, engine="openpyxl") as writer:
        frame.to_excel(writer, index=False, sheet_name="catalog")
        sheet = writer.sheets["catalog"]
        sheet.freeze_panes = "A2"
        for idx, column in enumerate(frame.columns, start=1):
            max_len = max([len(str(column)), *[len(str(x)) for x in frame[column].head(200)]])
            sheet.column_dimensions[get_column_letter(idx)].width = min(max(max_len * 0.95, 14), 60)


def export_catalogs(products: list[CatalogProduct], output_dir: Path) -> tuple[Path, Path, pd.DataFrame, pd.DataFrame]:
    full_df = products_to_dataframe(products)
    filtered_products = filter_products(products)
    filtered_df = products_to_dataframe(filtered_products)

    full_path = output_dir / "wildberries_full_catalog.xlsx"
    filtered_path = output_dir / "wildberries_filtered_catalog.xlsx"

    save_xlsx(full_df, full_path)
    save_xlsx(filtered_df, filtered_path)
    return full_path, filtered_path, full_df, filtered_df
