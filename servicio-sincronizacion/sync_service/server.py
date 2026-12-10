import logging
import signal
from concurrent.futures import ThreadPoolExecutor
from threading import Event, Thread

import grpc
import httpx
import psycopg
from psycopg_pool import PoolTimeout

from shared.db import make_pool
from shared.generated import precios_pb2 as pb
from shared.generated import precios_pb2_grpc as rpc
from shared.repository import Conflict, Missing, Repository
from shared.settings import Settings
from sync_service.engine import SyncEngine
from sync_service.shopify import ShopifyAdapter


def operation_message(row):
    return pb.Operacion(
        id_operacion=row["id_operacion"],
        id_producto=row["id_producto"],
        version=row["version"],
        precio_objetivo=format(row["precio_objetivo"], ".2f"),
        estado=pb.Estado.Value(row["estado"]),
        cantidad_intentos=row["cantidad_intentos"],
        ultimo_error=row["ultimo_error"] or "",
    )


class SyncService(rpc.SincronizacionPreciosServicer):
    def __init__(self, repository):
        self.repository = repository

    def Health(self, request, context):
        try:
            self.repository.health()
            return pb.Salud(ready=True)
        except (psycopg.Error, PoolTimeout):
            context.abort(grpc.StatusCode.UNAVAILABLE, "Persistencia no disponible")

    def _operation(self, request, context, reconcile=False):
        if request.id_operacion <= 0:
            context.abort(grpc.StatusCode.INVALID_ARGUMENT, "ID de operación inválido")
        try:
            row = (
                self.repository.schedule_reconciliation(request.id_operacion)
                if reconcile
                else self.repository.operation(request.id_operacion)
            )
            return operation_message(row)
        except Missing as error:
            context.abort(grpc.StatusCode.NOT_FOUND, str(error))
        except Conflict as error:
            context.abort(grpc.StatusCode.FAILED_PRECONDITION, str(error))
        except (psycopg.Error, PoolTimeout):
            context.abort(grpc.StatusCode.UNAVAILABLE, "Persistencia no disponible")

    def SolicitarSincronizacion(self, request, context):
        return self._operation(request, context)

    def ConsultarSincronizacion(self, request, context):
        return self._operation(request, context)

    def ReconciliarOperacion(self, request, context):
        return self._operation(request, context, reconcile=True)


def build_server(repository, bind):
    server = grpc.server(ThreadPoolExecutor(max_workers=10))
    rpc.add_SincronizacionPreciosServicer_to_server(SyncService(repository), server)
    port = server.add_insecure_port(bind)
    if not port:
        raise RuntimeError("Puerto gRPC no disponible")
    return server, port


def main():
    logging.basicConfig(level=logging.INFO)
    settings = Settings()
    pool = make_pool(settings.database_url.get_secret_value())
    pool.open(wait=True, timeout=10)
    repository = Repository(pool)
    repository.health()
    stop = Event()
    server, _ = build_server(repository, settings.grpc_bind)
    with httpx.Client(timeout=settings.shopify_timeout_seconds, follow_redirects=False) as client:
        engine = SyncEngine(repository, ShopifyAdapter(settings, client), settings)
        worker = Thread(target=engine.run, args=(stop,), name="sync-outbox", daemon=True)
        worker.start()
        server.start()
        logging.info("Sincronización gRPC en %s; destino=%s", settings.grpc_bind, settings.shopify_mode)

        def shutdown(*_):
            stop.set()
            server.stop(5)

        signal.signal(signal.SIGINT, shutdown)
        signal.signal(signal.SIGTERM, shutdown)
        try:
            server.wait_for_termination()
        finally:
            stop.set()
            worker.join(timeout=settings.shopify_timeout_seconds * 2 + 5)
            server.stop(5).wait()
    pool.close()
