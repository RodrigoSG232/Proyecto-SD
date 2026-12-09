"""Pruebas con PostgreSQL real y gRPC real; usan un schema único y lo eliminan al finalizar."""

import os
from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

import grpc
import psycopg
import pytest
from fastapi.testclient import TestClient
from psycopg import sql
from psycopg.conninfo import make_conninfo

from services.gateway.main import create_app
from services.orders.migrate import migrate
from services.orders.repository import OrderRepository, make_pool
from services.orders.server import build_server
from shared.generated import orders_pb2 as pb
from shared.generated import orders_pb2_grpc as rpc
from shared.settings import Settings

pytestmark = pytest.mark.integration


@pytest.fixture(scope="module")
def database():
    url = os.environ.get("TEST_DATABASE_URL")
    if not url:
        pytest.skip("Falta TEST_DATABASE_URL de una base de pruebas")
    schema = f"test_{uuid4().hex}"
    with psycopg.connect(url, autocommit=True) as connection:
        connection.execute(sql.SQL("CREATE SCHEMA {} ").format(sql.Identifier(schema)))
    connection_string = make_conninfo(url, options=f"-c search_path={schema}")
    try:
        migrate(connection_string)
        migrate(connection_string)  # No reaplica ni destruye la migración existente.
        pool = make_pool(connection_string)
        # Conserva search_path junto con los límites de consulta del pool.
        pool.kwargs["options"] += f" -c search_path={schema}"
        pool.open(wait=True)
        try:
            yield pool
        finally:
            pool.close()
    finally:
        with psycopg.connect(url, autocommit=True) as connection:
            connection.execute(sql.SQL("DROP SCHEMA {} CASCADE").format(sql.Identifier(schema)))


@pytest.fixture(scope="module")
def grpc_service(database):
    server, port = build_server(OrderRepository(database), "127.0.0.1:0")
    server.start()
    try:
        yield f"127.0.0.1:{port}"
    finally:
        server.stop(1).wait()


def request():
    return pb.CreateOrderRequest(
        idempotency_key=str(uuid4()),
        customer_name="Ana",
        currency="PEN",
        items=[
            pb.OrderItem(product_id="test-lomo", title="Lomo", quantity=2, unit_price_cents=2800)
        ],
    )


def test_concurrent_retries_create_exactly_one_order(grpc_service, database):
    payload = request()
    with grpc.insecure_channel(grpc_service) as channel:
        stub = rpc.OrderServiceStub(channel)
        with ThreadPoolExecutor(max_workers=8) as executor:
            orders = list(executor.map(lambda _: stub.CreateOrder(payload, timeout=5), range(8)))
        assert len({order.id for order in orders}) == 1
        assert orders[0].total_cents == 5600
        assert stub.GetOrder(pb.GetOrderRequest(id=orders[0].id), timeout=5).id == orders[0].id
        payload.items[0].quantity = 3
        with pytest.raises(grpc.RpcError) as error:
            stub.CreateOrder(payload, timeout=5)
        assert error.value.code() == grpc.StatusCode.ALREADY_EXISTS
    with database.connection() as connection:
        count = connection.execute(
            "SELECT count(*) AS n FROM orders WHERE idempotency_key=%s", (payload.idempotency_key,)
        ).fetchone()["n"]
        assert count == 1


def test_http_to_grpc_to_postgresql(grpc_service):
    app = create_app(Settings(_env_file=None, grpc_target=grpc_service))
    with TestClient(app) as client:
        assert client.get("/ready").status_code == 200
        key = str(uuid4())
        body = {"customer_name": "María", "items": [{"product_id": "demo-lomo", "quantity": 2}]}
        response = client.post("/api/orders", headers={"Idempotency-Key": key}, json=body)
        assert response.status_code == 201, response.text
        order = response.json()
        assert order["total_cents"] == 5600
        assert order["currency"] == "PEN"
        assert client.get(f"/api/orders/{order['id']}").json() == order
        retry = client.post("/api/orders", headers={"Idempotency-Key": key}, json=body)
        assert retry.json()["id"] == order["id"]
        body["items"][0]["quantity"] = 3
        assert (
            client.post("/api/orders", headers={"Idempotency-Key": key}, json=body).status_code
            == 409
        )
        assert client.get(f"/api/orders/{uuid4()}").status_code == 404


def test_rejects_invalid_rpc_payload(grpc_service):
    payload = request()
    payload.items[0].quantity = -1
    with grpc.insecure_channel(grpc_service) as channel:
        with pytest.raises(grpc.RpcError) as error:
            rpc.OrderServiceStub(channel).CreateOrder(payload, timeout=5)
        assert error.value.code() == grpc.StatusCode.INVALID_ARGUMENT
