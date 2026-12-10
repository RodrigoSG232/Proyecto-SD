import logging
import time
from datetime import UTC, datetime, timedelta

from psycopg.types.json import Jsonb

from shared.repository import Missing, Repository
from sync_service.shopify import RemoteFailure, ShopifyAdapter

logger = logging.getLogger(__name__)


class SyncEngine:
    def __init__(self, repository: Repository, adapter: ShopifyAdapter, settings):
        self.repository, self.adapter, self.settings = repository, adapter, settings

    def process(self, operation_id):
        """Un solo envío por producto entre procesos; no retiene transacción durante HTTP."""
        initial = self.repository.operation(operation_id)
        lock_key = f"product:{initial['id_producto']}"
        with self.repository.pool.connection() as c:
            locked = c.execute(
                "SELECT pg_try_advisory_lock(hashtextextended(%s,0)) AS acquired",
                (lock_key,),
            ).fetchone()["acquired"]
            c.commit()
            if not locked:
                return False
            try:
                return self._process_locked(c, initial)
            finally:
                if c.info.transaction_status:
                    c.rollback()
                c.execute("SELECT pg_advisory_unlock(hashtextextended(%s,0))", (lock_key,))
                c.commit()

    def _process_locked(self, c, initial):
        with c.transaction():
            product = c.execute(
                "SELECT * FROM productos WHERE id_producto=%s FOR UPDATE",
                (initial["id_producto"],),
            ).fetchone()
            op = c.execute(
                "SELECT * FROM operaciones_sync WHERE id_operacion=%s FOR UPDATE",
                (initial["id_operacion"],),
            ).fetchone()
            if op["estado"] not in {"PENDIENTE", "REINTENTO", "INCIERTO", "ENVIANDO"}:
                return False
            if op["proximo_reintento"] is None or op["proximo_reintento"] > datetime.now(UTC):
                return False
            reconcile = op["estado"] in {"INCIERTO", "ENVIANDO"}
            # Un resultado remoto incierto anterior bloquea TODAS las escrituras siguientes.
            blocker = c.execute(
                "SELECT 1 FROM operaciones_sync WHERE id_producto=%s AND id_operacion<>%s "
                "AND estado IN ('INCIERTO','ENVIANDO') LIMIT 1",
                (op["id_producto"], op["id_operacion"]),
            ).fetchone()
            if blocker and not reconcile:
                return False
            if not reconcile and op["version"] < product["version_precio"]:
                c.execute(
                    "UPDATE operaciones_sync SET estado='OBSOLETO', proximo_reintento=NULL, "
                    "updated_at=now() WHERE id_operacion=%s",
                    (op["id_operacion"],),
                )
                return True
            if not reconcile and op["cantidad_intentos"] >= self.settings.sync_max_attempts:
                c.execute(
                    "UPDATE operaciones_sync SET estado='ERROR', ultimo_error='Máximo de intentos', "
                    "proximo_reintento=NULL, updated_at=now() WHERE id_operacion=%s",
                    (op["id_operacion"],),
                )
                return True
            number = op["cantidad_intentos"] + 1
            c.execute(
                "UPDATE operaciones_sync SET estado=%s, cantidad_intentos=%s, updated_at=now() WHERE id_operacion=%s",
                ("INCIERTO" if reconcile else "ENVIANDO", number, op["id_operacion"]),
            )
            # Se registra ANTES de enviar, de modo que un crash deja una pista durable.
            c.execute(
                "INSERT INTO intentos_sync (id_operacion,numero_intento,resultado) VALUES (%s,%s,%s)",
                (op["id_operacion"], number, "RECONCILIANDO" if reconcile else "ENVIANDO"),
            )
        start = time.monotonic()
        payload, failure = None, None
        try:
            if reconcile:
                price = self.adapter.read(product)
                if price != op["precio_objetivo"]:
                    raise RemoteFailure(
                        "El precio remoto aún no confirma el cambio; no se reenvía",
                        code="NOT_CONFIRMED",
                        uncertain=True,
                    )
                payload = {"price": format(price, ".2f"), "reconciled": True}
            else:
                payload = self.adapter.write(product, op["precio_objetivo"])
        except RemoteFailure as error:
            failure = error
        except Exception:
            # Una excepción inesperada después de comenzar puede tener efectos remotos.
            logger.exception("Fallo inesperado procesando operación %s", op["id_operacion"])
            failure = RemoteFailure("Resultado remoto desconocido", code="UNEXPECTED", uncertain=True)
        elapsed = min(2_147_483_647, int((time.monotonic() - start) * 1000))
        self._finish(c, op, number, elapsed, payload, failure, reconcile)
        return True

    def _finish(self, c, op, number, elapsed, payload, failure, reconcile):
        state, result, code, message, next_time = "SINCRONIZADO", "EXITO", "200", None, None
        if reconcile:
            result = "RECONCILIADO"
        if failure:
            message, code = str(failure), failure.code
            uncertain = reconcile or failure.uncertain
            if uncertain:
                state = result = "INCIERTO"
            elif failure.retry and number < self.settings.sync_max_attempts:
                state = result = "REINTENTO"
            else:
                state = result = "ERROR"
            if state in {"INCIERTO", "REINTENTO"} and number < self.settings.sync_max_attempts:
                delay = max(
                    failure.retry_after,
                    min(300, self.settings.sync_retry_seconds * 2 ** (number - 1)),
                )
                next_time = datetime.now(UTC) + timedelta(seconds=delay)
        with c.transaction():
            c.execute(
                "UPDATE intentos_sync SET resultado=%s,codigo_respuesta=%s,mensaje_error=%s,"
                "duracion_ms=%s,respuesta_shopify=%s WHERE id_operacion=%s AND numero_intento=%s",
                (
                    result,
                    code,
                    message,
                    elapsed,
                    Jsonb(payload) if payload else None,
                    op["id_operacion"],
                    number,
                ),
            )
            c.execute(
                "UPDATE operaciones_sync SET estado=%s,ultimo_error=%s,proximo_reintento=%s,"
                "updated_at=now(),fecha_sincronizacion=CASE WHEN %s='SINCRONIZADO' THEN now() "
                "ELSE fecha_sincronizacion END WHERE id_operacion=%s",
                (state, message, next_time, state, op["id_operacion"]),
            )
            if state == "SINCRONIZADO":
                c.execute(
                    "UPDATE productos SET precio_sincronizado=%s,version_sincronizada=%s,updated_at=now() "
                    "WHERE id_producto=%s AND version_sincronizada<=%s",
                    (op["precio_objetivo"], op["version"], op["id_producto"], op["version"]),
                )

    def run(self, stop):
        while not stop.is_set():
            try:
                for operation_id in self.repository.due():
                    if stop.is_set():
                        break
                    try:
                        self.process(operation_id)
                    except Missing:
                        continue
            except Exception:
                logger.exception("El worker no pudo completar el ciclo; volverá a consultar PostgreSQL")
            stop.wait(self.settings.sync_poll_seconds)
