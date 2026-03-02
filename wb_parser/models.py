from __future__ import annotations

from pydantic import BaseModel, Field


class Seller(BaseModel):
    name: str = ""
    id: int | None = None
    url: str = ""


class CatalogProduct(BaseModel):
    product_url: str
    article: int
    name: str
    price: float
    description: str
    image_urls: list[str] = Field(default_factory=list)
    characteristics: dict[str, list[dict[str, str]]] = Field(default_factory=dict)
    seller: Seller = Field(default_factory=Seller)
    sizes: list[str] = Field(default_factory=list)
    total_stock: int = 0
    rating: float = 0.0
    reviews_count: int = 0
    country: str = ""


class ParseResult(BaseModel):
    products: list[CatalogProduct]
    query: str
    stats: dict[str, int] = Field(default_factory=dict)
