import logging
import re
import signal
from concurrent.futures import ThreadPoolExecutor
from uuid import UUID

import grpc
import psycopg
from psycopg_pool import PoolTimeout

from services.orders.repository import IdempotencyConflict, OrderRepository, make_pool
from shared.generated import orders_pb2 as pb
from shared.generated import orders_pb2_grpc as rpc
from shared.settings import Settings

logger = logging.getLogger(__name__)


def validate(request):
    UUID(request.idempotency_key)
    if not 1 <= len(request.customer_name.strip()) <= 100:
        raise ValueError("El nombre debe tener entre 1 y 100 caracteres")
    if not re.fullmatch(r"[A-Z]{3}", request.currency):
        raise ValueError("Moneda inválida")
    if not 1 <= len(request.items) <= 50:
        raise ValueError("Se requieren entre 1 y 50 líneas")
    ids = set()
    for item in request.items:
        if not item.product_id or len(item.product_id) > 200 or item.product_id in ids:
            raise ValueError("Producto inválido o duplicado")
        ids.add(item.product_id)
        if not 1 <= item.quantity <= 99 or not 1 <= item.unit_price_cents <= 100_000_000:
            raise ValueError("Cantidad o precio fuera de rango")
        if not 1 <= len(item.title) <= 300:
            raise ValueError("Nombre de producto inválido")


def to_message(row):
    return pb.Order(
        id=str(row["id"]),
        customer_name=row["customer_name"],
        status=row["status"],
        currency=row["currency"],
        total_cents=row["total_cents"],
        items=[pb.OrderItem(**item) for item in row["items"]],
        created_at=row["created_at"].isoformat(),
    )


class OrderService(rpc.OrderServiceServicer):
    def __init__(self, repository: OrderRepository):
        self.repository = repository

    def Health(self, request, context):
        try:
            self.repository.health()
            return pb.HealthResponse(ready=True)
        except (psycopg.Error, PoolTimeout):
            context.abort(grpc.StatusCode.UNAVAILABLE, "Base de datos no disponible")

    def CreateOrder(self, request, context):
        try:
            validate(request)
            items = [
                dict(
                    product_id=i.product_id,
                    title=i.title,
                    quantity=i.quantity,
                    unit_price_cents=i.unit_price_cents,
                )
                for i in request.items
            ]
            return to_message(
                self.repository.create(
                    str(UUID(request.idempotency_key)),
                    request.customer_name.strip(),
                    request.currency,
                    items,
                )
            )
        except ValueError as error:
            context.abort(grpc.StatusCode.INVALID_ARGUMENT, str(error))
        except IdempotencyConflict as error:
            context.abort(grpc.StatusCode.ALREADY_EXISTS, str(error))
        except (psycopg.Error, PoolTimeout):
            logger.exception("No se pudo persistir el pedido")
            context.abort(grpc.StatusCode.UNAVAILABLE, "Persistencia no disponible; reintenta")

    def GetOrder(self, request, context):
        try:
            order_id = str(UUID(request.id))
            row = self.repository.get(order_id)
            if row is None:
                context.abort(grpc.StatusCode.NOT_FOUND, "Pedido no encontrado")
            return to_message(row)
        except ValueError:
            context.abort(grpc.StatusCode.INVALID_ARGUMENT, "ID inválido")
        except (psycopg.Error, PoolTimeout):
            context.abort(grpc.StatusCode.UNAVAILABLE, "Persistencia no disponible")


def build_server(repository: OrderRepository, bind: str):
    server = grpc.server(ThreadPoolExecutor(max_workers=10))
    rpc.add_OrderServiceServicer_to_server(OrderService(repository), server)
    port = server.add_insecure_port(bind)
    if not port:
        raise RuntimeError(f"No se pudo escuchar en {bind}")
    return server, port


def main():
    logging.basicConfig(level=logging.INFO)
    settings = Settings()
    pool = make_pool(settings.database_url)
    pool.open(wait=True, timeout=10)
    server, _ = build_server(OrderRepository(pool), settings.grpc_bind)
    server.start()
    logger.info("Servicio de pedidos gRPC en %s", settings.grpc_bind)

    def stop(*_):
        server.stop(5)

    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)
    try:
        server.wait_for_termination()
    finally:
        server.stop(5).wait()
        pool.close()


if __name__ == "__main__":
    main()
