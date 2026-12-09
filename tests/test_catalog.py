import httpx
import pytest
from pydantic import ValidationError

from services.gateway.catalog import Catalog, CatalogError
from shared.settings import Settings


def settings():
    return Settings(
        _env_file=None,
        catalog_mode="shopify",
        shopify_shop="test.myshopify.com",
        shopify_admin_access_token="test-token",
    )


def test_shopify_prices_and_server_side_authentication():
    def handler(request):
        assert request.url == "https://test.myshopify.com/admin/api/2026-10/graphql.json"
        assert request.headers["X-Shopify-Access-Token"] == "test-token"
        return httpx.Response(
            200,
            json={
                "data": {
                    "shop": {"currencyCode": "PEN"},
                    "productVariants": {
                        "nodes": [
                            {
                                "id": "gid://shopify/ProductVariant/1",
                                "title": "Default Title",
                                "price": "28.35",
                                "product": {
                                    "title": "Lomo",
                                    "description": "Al wok",
                                    "status": "ACTIVE",
                                },
                            }
                        ]
                    },
                }
            },
        )

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        product = Catalog(settings(), client).products()[0]
        assert product.price_cents == 2835
        assert product.title == "Lomo"
        assert product.currency == "PEN"


@pytest.mark.parametrize(
    "status,payload",
    [
        (200, {"errors": [{"message": "Throttled"}]}),
        (429, {}),
        (401, {}),
        (200, {}),
    ],
)
def test_shopify_errors_do_not_fall_back_to_demo(status, payload):
    with httpx.Client(
        transport=httpx.MockTransport(lambda _: httpx.Response(status, json=payload))
    ) as client:
        with pytest.raises(CatalogError):
            Catalog(settings(), client).products()


def test_shopify_fails_closed_on_version_fallback():
    with httpx.Client(
        transport=httpx.MockTransport(
            lambda _: httpx.Response(
                200, headers={"X-Shopify-API-Version": "2027-01"}, json={"data": {}}
            )
        )
    ) as client:
        with pytest.raises(CatalogError, match="versión"):
            Catalog(settings(), client).products()


def test_shopify_restricts_destination_and_requires_token():
    with pytest.raises(ValidationError):
        Settings(_env_file=None, catalog_mode="shopify", shopify_shop="localhost:1234")


def test_demo_never_uses_network():
    def unexpected(_):
        raise AssertionError("Demo no debe hacer consultas Shopify")

    with httpx.Client(transport=httpx.MockTransport(unexpected)) as client:
        assert len(Catalog(Settings(_env_file=None), client).products()) == 4
