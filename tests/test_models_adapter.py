from decimal import Decimal

import httpx
import pytest
from pydantic import ValidationError
from sync_service.shopify import RemoteFailure, ShopifyAdapter

from shared.models import PriceChange
from shared.settings import Settings


@pytest.mark.parametrize("price", ["-1", "1.001", "NaN", "Infinity", "1e2", "10000000000", "1,20", 29.9])
def test_invalid_price_rejected(price):
    with pytest.raises(ValidationError):
        PriceChange(precio_nuevo=price, version_esperada="1")


def test_exact_decimal_and_version_limits():
    assert PriceChange(precio_nuevo="0", version_esperada="1").amount == Decimal("0.00")
    assert PriceChange(precio_nuevo="9999999999.99", version_esperada="1").amount == Decimal("9999999999.99")
    with pytest.raises(ValidationError):
        PriceChange(precio_nuevo="1", version_esperada="9223372036854775807")


def test_settings_require_real_token_and_restrict_simulator_destination():
    with pytest.raises(ValidationError):
        Settings(_env_file=None, shopify_mode="shopify", shopify_shop="test.myshopify.com")
    with pytest.raises(ValidationError):
        Settings(_env_file=None, simulator_url="https://untrusted.example")


def test_real_graphql_mutation_and_auth_header():
    requests = []
    product = dict(
        shopify_product_id="gid://shopify/Product/1",
        shopify_variant_id="gid://shopify/ProductVariant/2",
        moneda="PEN",
        categoria=None,
    )

    def handler(request):
        import json

        body = json.loads(request.content)
        requests.append(body)
        assert request.headers["X-Shopify-Access-Token"] == "test-only"
        assert str(request.url) == "https://test.myshopify.com/admin/api/2026-10/graphql.json"
        if "mutation" not in body["query"]:
            return httpx.Response(
                200,
                json={
                    "data": {
                        "shop": {"currencyCode": "PEN"},
                        "productVariant": {
                            "id": product["shopify_variant_id"],
                            "price": "28.00",
                            "product": {"id": product["shopify_product_id"]},
                        },
                    }
                },
            )
        assert body["variables"]["variants"] == [{"id": product["shopify_variant_id"], "price": "29.90"}]
        return httpx.Response(
            200,
            json={
                "data": {
                    "productVariantsBulkUpdate": {
                        "productVariants": [{"id": product["shopify_variant_id"], "price": "29.90"}],
                        "userErrors": [],
                    }
                }
            },
        )

    settings = Settings(
        _env_file=None,
        shopify_mode="shopify",
        shopify_shop="test.myshopify.com",
        shopify_admin_access_token="test-only",
    )
    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        result = ShopifyAdapter(settings, client).write(product, Decimal("29.90"))
    assert result["price"] == "29.90"
    assert len(requests) == 2


@pytest.mark.parametrize(
    "status,body,retry,uncertain",
    [
        (429, {}, True, False),
        (503, {}, False, True),
        (401, {}, False, False),
        (200, {"errors": [{"extensions": {"code": "THROTTLED"}}]}, True, False),
        (200, {"errors": [{"message": "private server detail"}]}, False, True),
        (200, {}, False, True),
    ],
)
def test_remote_failure_classification(status, body, retry, uncertain):
    with httpx.Client(transport=httpx.MockTransport(lambda _: httpx.Response(status, json=body))) as client:
        with pytest.raises(RemoteFailure) as captured:
            ShopifyAdapter(Settings(_env_file=None), client).request("mutation X", {})
    assert captured.value.retry == retry
    assert captured.value.uncertain == uncertain
    assert "private server detail" not in str(captured.value)


def test_preflight_timeout_safe_to_retry_without_marking_write_uncertain():
    def handler(request):
        raise httpx.ReadTimeout("test", request=request)

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        adapter = ShopifyAdapter(Settings(_env_file=None), client)
        with pytest.raises(RemoteFailure) as captured:
            adapter.write(dict(shopify_variant_id="x", categoria=None), Decimal("1"))
    assert captured.value.retry and not captured.value.uncertain


def test_simulator_never_receives_real_access_token():
    def handler(request):
        assert "X-Shopify-Access-Token" not in request.headers
        return httpx.Response(200, json={"data": {}})

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        settings = Settings(_env_file=None, shopify_admin_access_token="must-stay-private")
        ShopifyAdapter(settings, client).request("query X", {})
