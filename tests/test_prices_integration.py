from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

import grpc
import psycopg
import pytest
from app.main import create_app
from fastapi.testclient import TestClient

from shared.generated import precios_pb2 as pb
from shared.generated import precios_pb2_grpc as rpc
from shared.models import PriceChange
from shared.repository import Conflict
from shared.settings import Settings

pytestmark = pytest.mark.integration


def change(repository, product, *, price="120.00", version="1", key=None, reason="Ajuste"):
    return repository.change_price(
        product["id_producto"],
        key or str(uuid4()),
        PriceChange(
            precio_nuevo=price,
            version_esperada=version,
            motivo=reason,
        ),
    )


def test_same_key_eight_concurrent_calls_create_one_change(repository, product):
    key = str(uuid4())
    with ThreadPoolExecutor(max_workers=8) as executor:
        results = list(executor.map(lambda _: change(repository, product, key=key), range(8)))
    assert len({op["id_operacion"] for _, op in results}) == 1
    assert repository.product(product["id_producto"])["version_precio"] == 2
    assert len(repository.history(product["id_producto"])) == 1
    assert len(repository.operations()) == 1


@pytest.mark.parametrize("field,value", [("price", "90.00"), ("reason", "Otro motivo"), ("version", "2")])
def test_same_key_different_body_conflicts(repository, product, field, value):
    key = str(uuid4())
    change(repository, product, key=key)
    with pytest.raises(Conflict):
        change(repository, product, key=key, **{field: value})


def test_concurrent_prices_same_expected_version_one_wins(repository, product):
    def attempt(price):
        try:
            change(repository, product, price=price)
            return "ok"
        except Conflict:
            return "conflict"

    with ThreadPoolExecutor(max_workers=2) as executor:
        results = list(executor.map(attempt, ["120.00", "90.00"]))
    assert sorted(results) == ["conflict", "ok"]
    assert len(repository.history(product["id_producto"])) == 1
    assert len(repository.operations()) == 1


def test_database_failure_rolls_back_product_history_and_operation(repository, product):
    with repository.pool.connection() as c:
        c.execute("""CREATE FUNCTION reject_operation() RETURNS trigger LANGUAGE plpgsql AS $$
                     BEGIN RAISE EXCEPTION 'simulated disk failure'; END $$""")
        c.execute("""CREATE TRIGGER fail_operation BEFORE INSERT ON operaciones_sync
                     FOR EACH ROW EXECUTE FUNCTION reject_operation()""")
    with pytest.raises(psycopg.Error):
        change(repository, product)
    unchanged = repository.product(product["id_producto"])
    assert unchanged["precio_actual"] == product["precio_actual"]
    assert unchanged["version_precio"] == 1
    assert repository.history(product["id_producto"]) == []
    assert repository.operations() == []


def test_http_rest_uses_real_grpc_and_same_idempotency(client, product, repository):
    key = str(uuid4())
    body = dict(precio_nuevo="29.90", version_esperada="1", motivo="Carta")
    path = f"/api/v1/productos/{product['id_producto']}/precio"
    assert client.get("/ready").status_code == 200
    response = client.put(path, headers={"Idempotency-Key": key}, json=body)
    assert response.status_code == 202, response.text
    result = response.json()
    assert result["notificacion_grpc"] == "recibida"
    assert result["producto"]["precio_actual"] == "29.90"
    assert result["producto"]["version_precio"] == "2"
    assert isinstance(result["operacion"]["id_operacion"], str)
    assert (
        client.put(path, headers={"Idempotency-Key": key}, json=body).json()["operacion"]["id_operacion"]
        == result["operacion"]["id_operacion"]
    )
    assert len(repository.operations()) == 1
    assert client.put(path, headers={"Idempotency-Key": str(uuid4())}, json=body).status_code == 409
    assert client.get(f"/api/v1/operaciones/{result['operacion']['id_operacion']}").status_code == 200
    assert client.get("/api/v1/productos/9223372036854775807").status_code == 404


def test_grpc_down_still_commits_durable_operation(repository, product):
    # Dirección válida sin servidor; la llamada tiene deadline acotado.
    settings = Settings(_env_file=None, grpc_target="127.0.0.1:1", grpc_timeout_seconds=0.1)
    with TestClient(create_app(settings, repository)) as client:
        assert client.get("/ready").status_code == 503
        response = client.put(
            f"/api/v1/productos/{product['id_producto']}/precio",
            json={
                "precio_nuevo": "90.00",
                "version_esperada": "1",
            },
            headers={"Idempotency-Key": str(uuid4())},
        )
        assert response.status_code == 202
        assert response.json()["notificacion_grpc"] == "pendiente"
        op = response.json()["operacion"]
        assert client.get(f"/api/v1/operaciones/{op['id_operacion']}").status_code == 200
    assert len(repository.due()) == 1


@pytest.mark.parametrize(
    "body,key",
    [
        ({"precio_nuevo": "-1", "version_esperada": "1"}, "valid"),
        ({"precio_nuevo": "1.001", "version_esperada": "1"}, "valid"),
        ({"precio_nuevo": 1.5, "version_esperada": "1"}, "valid"),
        ({"precio_nuevo": "1", "version_esperada": "1", "precio_sincronizado": "1"}, "valid"),
        ({"precio_nuevo": "1", "version_esperada": "1"}, "x" * 101),
    ],
)
def test_invalid_requests_write_nothing(client, product, repository, body, key):
    response = client.put(
        f"/api/v1/productos/{product['id_producto']}/precio",
        json=body,
        headers={"Idempotency-Key": key},
    )
    assert response.status_code == 422
    assert repository.operations() == []


def test_grpc_contract_errors_and_state(rpc_target, repository, product):
    _, op = change(repository, product)
    with grpc.insecure_channel(rpc_target) as channel:
        stub = rpc.SincronizacionPreciosStub(channel)
        row = stub.ConsultarSincronizacion(pb.SolicitudOperacion(id_operacion=op["id_operacion"]), timeout=2)
        assert row.precio_objetivo == "120.00" and row.estado == pb.PENDIENTE
        with pytest.raises(grpc.RpcError) as error:
            stub.ConsultarSincronizacion(pb.SolicitudOperacion(id_operacion=-1), timeout=2)
        assert error.value.code() == grpc.StatusCode.INVALID_ARGUMENT
        with pytest.raises(grpc.RpcError) as error:
            stub.ReconciliarOperacion(pb.SolicitudOperacion(id_operacion=op["id_operacion"]), timeout=2)
        assert error.value.code() == grpc.StatusCode.FAILED_PRECONDITION
