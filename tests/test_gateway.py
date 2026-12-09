import grpc
import pytest
from fastapi.testclient import TestClient

from services.gateway.main import create_app
from shared.settings import Settings


@pytest.fixture
def client():
    with TestClient(create_app(Settings(_env_file=None))) as client:
        yield client


def test_browser_cannot_override_price(client):
    response = client.post(
        "/api/orders",
        headers={"Idempotency-Key": "13036402-64a0-4bc9-8fd0-adf107c9df11"},
        json={
            "customer_name": "Ana",
            "items": [{"product_id": "demo-lomo", "quantity": 1, "unit_price_cents": 1}],
        },
    )
    assert response.status_code == 422


@pytest.mark.parametrize("name,quantity", [("  ", 1), ("Ana", 0), ("Ana", 100), ("Ana", 1.2)])
def test_invalid_orders_rejected(client, name, quantity):
    response = client.post(
        "/api/orders",
        headers={"Idempotency-Key": "13036402-64a0-4bc9-8fd0-adf107c9df11"},
        json={"customer_name": name, "items": [{"product_id": "demo-lomo", "quantity": quantity}]},
    )
    assert response.status_code == 422


def test_idempotency_key_required(client):
    response = client.post(
        "/api/orders",
        json={"customer_name": "Ana", "items": [{"product_id": "demo-lomo", "quantity": 1}]},
    )
    assert response.status_code == 422


def test_rpc_timeout_becomes_gateway_timeout(client):
    class Timeout(grpc.RpcError):
        def code(self):
            return grpc.StatusCode.DEADLINE_EXCEEDED

        def details(self):
            return "private details"

    class Unavailable:
        def Health(self, *args, **kwargs):
            raise Timeout()

    client.app.state.orders = Unavailable()
    response = client.get("/ready")
    assert response.status_code == 504
    assert "private" not in response.text


def test_cors_only_allows_configured_origins(client):
    response = client.options(
        "/api/orders",
        headers={"Origin": "https://untrusted.example", "Access-Control-Request-Method": "POST"},
    )
    assert "access-control-allow-origin" not in response.headers
