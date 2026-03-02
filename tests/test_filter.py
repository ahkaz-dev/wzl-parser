from wb_parser.exporters import filter_products
from wb_parser.models import CatalogProduct, Seller


def _sample(country: str, rating: float, price: float) -> CatalogProduct:
    return CatalogProduct(
        product_url="https://example.com",
        article=1,
        name="item",
        price=price,
        description="desc",
        image_urls=[],
        characteristics={},
        seller=Seller(name="s"),
        sizes=[],
        total_stock=0,
        rating=rating,
        reviews_count=0,
        country=country,
    )


def test_filter_products_task_rules() -> None:
    products = [
        _sample("Россия", 4.6, 9900),
        _sample("Китай", 4.8, 9000),
        _sample("Россия", 4.4, 9000),
        _sample("Россия", 4.9, 12000),
    ]
    filtered = filter_products(products)
    assert len(filtered) == 1
    assert filtered[0].country == "Россия"
