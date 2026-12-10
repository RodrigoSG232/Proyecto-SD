import time
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
from uuid import uuid4

import httpx
import pytest

from shared.models import PriceChange

pytestmark = pytest.mark.integration


def new_operation(repository, product, amount):
    current = repository.product(product["id_producto"])
    return repository.change_price(
        product["id_producto"],
        str(uuid4()),
        PriceChange(
            precio_nuevo=amount,
            version_esperada=str(current["version_precio"]),
        ),
    )[1]


def due_now(repository, operation_id):
    with repository.pool.connection() as c:
        c.execute(
            "UPDATE operaciones_sync SET proximo_reintento=now() WHERE id_operacion=%s",
            (operation_id,),
        )


def configure(live_simulator, mode, delay=0.4):
    url, _ = live_simulator
    response = httpx.post(url + "/control", json={"modo": mode, "demora_segundos": delay, "veces": 1}, trust_env=False)
    assert response.status_code == 200


def test_sync_confirms_remote_price_and_records_attempt(repository, product, engine, live_simulator):
    op = new_operation(repository, product, "100.00")
    assert engine.process(op["id_operacion"])
    result = repository.operation(op["id_operacion"])
    assert result["estado"] == "SINCRONIZADO"
    assert result["fecha_sincronizacion"] is not None
    assert repository.product(product["id_producto"])["precio_sincronizado"] == Decimal("100.00")
    assert engine.adapter.read(product) == Decimal("100.00")
    assert repository.attempts(op["id_operacion"])[0]["resultado"] == "EXITO"
    assert live_simulator[1].state.control["writes"] == 1


@pytest.mark.parametrize("mode", ["throttle", "error503"])
def test_retry_backoff_then_success(repository, product, engine, live_simulator, mode):
    configure(live_simulator, mode)
    op = new_operation(repository, product, "100.00")
    engine.process(op["id_operacion"])
    first = repository.operation(op["id_operacion"])
    assert first["estado"] == "REINTENTO"
    assert first["proximo_reintento"] is not None
    assert engine.process(op["id_operacion"]) is False  # Respeta el próximo reintento.
    due_now(repository, op["id_operacion"])
    engine.process(op["id_operacion"])
    assert repository.operation(op["id_operacion"])["estado"] == "SINCRONIZADO"
    assert [a["resultado"] for a in repository.attempts(op["id_operacion"])] == [
        "REINTENTO",
        "EXITO",
    ]
    assert live_simulator[1].state.control["writes"] == 1


def test_timeout_after_effect_reconciles_without_duplicate_write(repository, product, engine, live_simulator):
    configure(live_simulator, "timeout_after")
    op = new_operation(repository, product, "120.00")
    engine.process(op["id_operacion"])
    assert repository.operation(op["id_operacion"])["estado"] == "INCIERTO"
    assert engine.adapter.read(product) == Decimal("120.00")
    due_now(repository, op["id_operacion"])
    engine.process(op["id_operacion"])
    assert repository.operation(op["id_operacion"])["estado"] == "SINCRONIZADO"
    assert live_simulator[1].state.control["writes"] == 1
    assert repository.attempts(op["id_operacion"])[1]["resultado"] == "RECONCILIADO"


def test_100_120_90_delayed_old_write_cannot_overtake_latest(repository, product, engine, live_simulator):
    first = new_operation(repository, product, "100.00")
    engine.process(first["id_operacion"])
    configure(live_simulator, "slow", delay=0.5)
    slow = new_operation(repository, product, "120.00")
    engine.process(slow["id_operacion"])
    assert repository.operation(slow["id_operacion"])["estado"] == "INCIERTO"
    latest = new_operation(repository, product, "90.00")
    assert engine.process(latest["id_operacion"]) is False
    assert engine.adapter.read(product) == Decimal("100.00")
    time.sleep(0.55)  # La petición que ya hizo timeout termina en el servidor remoto.
    due_now(repository, slow["id_operacion"])
    engine.process(slow["id_operacion"])
    engine.process(latest["id_operacion"])
    assert engine.adapter.read(product) == Decimal("90.00")
    assert repository.product(product["id_producto"])["version_sincronizada"] == 4
    assert repository.operation(latest["id_operacion"])["estado"] == "SINCRONIZADO"


def test_queued_obsolete_version_is_not_sent(repository, product, engine, live_simulator):
    old = new_operation(repository, product, "120.00")
    new = new_operation(repository, product, "90.00")
    engine.process(old["id_operacion"])
    engine.process(new["id_operacion"])
    assert repository.operation(old["id_operacion"])["estado"] == "OBSOLETO"
    assert repository.attempts(old["id_operacion"]) == []
    assert engine.adapter.read(product) == Decimal("90.00")
    assert live_simulator[1].state.control["writes"] == 1


def test_two_workers_do_not_send_same_operation_twice(repository, product, engine, live_simulator):
    # Demora inferior al timeout para mantener el lock mientras compiten los workers.
    configure(live_simulator, "slow", delay=0.07)
    op = new_operation(repository, product, "120.00")
    with ThreadPoolExecutor(max_workers=2) as executor:
        results = list(executor.map(lambda _: engine.process(op["id_operacion"]), range(2)))
    assert sorted(results) == [False, True]
    assert repository.operation(op["id_operacion"])["estado"] == "SINCRONIZADO"
    assert live_simulator[1].state.control["writes"] == 1


def test_recovery_of_abandoned_sending_reconciles_instead_of_resending(repository, product, engine, live_simulator):
    op = new_operation(repository, product, "120.00")
    # Simula proceso caído después del efecto externo y antes del commit del resultado.
    engine.adapter.write(product, Decimal("120.00"))
    with repository.pool.connection() as c:
        c.execute(
            "UPDATE operaciones_sync SET estado='ENVIANDO',cantidad_intentos=1 WHERE id_operacion=%s",
            (op["id_operacion"],),
        )
        c.execute(
            "INSERT INTO intentos_sync (id_operacion,numero_intento,resultado) VALUES (%s,1,'ENVIANDO')",
            (op["id_operacion"],),
        )
    engine.process(op["id_operacion"])
    assert repository.operation(op["id_operacion"])["estado"] == "SINCRONIZADO"
    assert live_simulator[1].state.control["writes"] == 1


def test_unconfirmed_timeout_blocks_newer_writes_and_stops_automatic_reads(repository, product, engine, live_simulator):
    engine.settings.sync_max_attempts = 2
    configure(live_simulator, "timeout_before")
    op = new_operation(repository, product, "120.00")
    engine.process(op["id_operacion"])
    assert repository.operation(op["id_operacion"])["estado"] == "INCIERTO"
    newer = new_operation(repository, product, "90.00")
    due_now(repository, op["id_operacion"])
    engine.process(op["id_operacion"])
    result = repository.operation(op["id_operacion"])
    assert result["estado"] == "INCIERTO" and result["proximo_reintento"] is None
    assert engine.process(newer["id_operacion"]) is False
    assert live_simulator[1].state.control["writes"] == 0
    repository.schedule_reconciliation(op["id_operacion"])
    assert op["id_operacion"] in repository.due()
