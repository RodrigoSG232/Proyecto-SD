from decimal import Decimal

import httpx
from pydantic import BaseModel, Field

from shared.settings import Settings


class CatalogError(Exception):
    pass


class Product(BaseModel):
    id: str
    title: str
    description: str = ""
    price_cents: int = Field(gt=0, le=100_000_000)
    currency: str = Field(pattern=r"^[A-Z]{3}$")


DEMO_PRODUCTS = [
    Product(
        id="demo-lomo",
        title="Lomo saltado",
        price_cents=2800,
        currency="PEN",
        description="Lomo, cebolla y tomate al wok con papas y arroz.",
    ),
    Product(
        id="demo-aji",
        title="Ají de gallina",
        price_cents=2400,
        currency="PEN",
        description="Nuestra receta cremosa con arroz y papas.",
    ),
    Product(
        id="demo-causa",
        title="Causa limeña",
        price_cents=1800,
        currency="PEN",
        description="Papa amarilla, pollo y palta, con un toque de limón.",
    ),
    Product(
        id="demo-chicha",
        title="Chicha morada",
        price_cents=700,
        currency="PEN",
        description="Maíz morado, piña y canela. Vaso de 400 ml.",
    ),
]

QUERY = """
query ChaskiCatalog($first: Int!) {
  shop { currencyCode }
  productVariants(first: $first, query: "product_status:ACTIVE") {
    nodes { id title price product { title description status } }
  }
}
"""


class Catalog:
    def __init__(self, settings: Settings, client: httpx.Client):
        self.settings, self.client = settings, client

    def products(self) -> list[Product]:
        if self.settings.catalog_mode == "demo":
            return DEMO_PRODUCTS
        settings = self.settings
        url = (
            f"https://{settings.shopify_shop}/admin/api/{settings.shopify_api_version}/graphql.json"
        )
        try:
            response = self.client.post(
                url,
                headers={
                    "X-Shopify-Access-Token": settings.shopify_admin_access_token.get_secret_value()
                },
                json={"query": QUERY, "variables": {"first": 50}},
            )
            response.raise_for_status()
            payload = response.json()
            if payload.get("errors"):
                raise CatalogError("Shopify devolvió un error GraphQL o límite de consultas")
            actual_version = response.headers.get("X-Shopify-API-Version")
            if actual_version and actual_version != settings.shopify_api_version:
                raise CatalogError("Shopify usó otra versión; revisa SHOPIFY_API_VERSION")
            data = payload["data"]
            products = []
            for variant in data["productVariants"]["nodes"]:
                if variant["product"]["status"] != "ACTIVE":
                    continue
                cents = Decimal(variant["price"]) * 100
                # El contrato almacena dinero con dos decimales, sin redondeo silencioso.
                if cents != cents.to_integral_value():
                    raise CatalogError("El catálogo requiere precios con hasta dos decimales")
                name = variant["product"]["title"]
                if variant["title"] != "Default Title":
                    name += f" · {variant['title']}"
                products.append(
                    Product(
                        id=variant["id"],
                        title=name,
                        description=variant["product"]["description"],
                        price_cents=int(cents),
                        currency=data["shop"]["currencyCode"],
                    )
                )
            return products
        except CatalogError:
            raise
        except (httpx.HTTPError, ValueError, KeyError, TypeError, ArithmeticError) as error:
            raise CatalogError("Catálogo Shopify no disponible o respuesta inválida") from error
