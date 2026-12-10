import logging
from contextlib import asynccontextmanager
from typing import Annotated

import grpc
import httpx
import psycopg
from fastapi import FastAPI, Header, HTTPException, Path, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from psycopg_pool import PoolTimeout

from shared.db import make_pool
from shared.generated import precios_pb2 as pb
from shared.generated import precios_pb2_grpc as rpc
from shared.models import MAX_ID, PriceChange, json_row
from shared.repository import Conflict, Missing, Repository
from shared.settings import Settings

logger = logging.getLogger(__name__)
Id = Annotated[int, Path(gt=0, le=MAX_ID)]
Limit = Annotated[int, Query(ge=1, le=100)]
Offset = Annotated[int, Query(ge=0)]


def create_app(settings=None, repository=None):
    settings = settings or Settings()

    @asynccontextmanager
    async def lifespan(app):
        pool = None
        if repository is None:
            pool = make_pool(settings.database_url.get_secret_value())
            pool.open(wait=True, timeout=10)
        app.state.repository = repository or Repository(pool)
        app.state.repository.health()
        with grpc.insecure_channel(settings.grpc_target) as channel:
            app.state.sync = rpc.SincronizacionPreciosStub(channel)
            try:
                yield
            finally:
                if pool:
                    pool.close()

    app = FastAPI(title="Chaski Food · Catálogo y Precios", version="0.2.0", lifespan=lifespan)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_methods=["GET", "PUT", "POST"],
        allow_headers=["Content-Type", "Idempotency-Key"],
    )

    @app.exception_handler(Missing)
    async def missing(request, error):
        return JSONResponse(status_code=404, content={"detail": str(error)})

    @app.exception_handler(Conflict)
    async def conflict(request, error):
        return JSONResponse(status_code=409, content={"detail": str(error)})

    async def db_error(request, error):
        logger.warning("Persistencia no disponible (%s)", type(error).__name__)
        return JSONResponse(
            status_code=503,
            content={"detail": "PostgreSQL no disponible; reintenta con la misma clave"},
        )

    app.add_exception_handler(psycopg.Error, db_error)
    app.add_exception_handler(PoolTimeout, db_error)

    def call(method, operation_id):
        try:
            return method(
                pb.SolicitudOperacion(id_operacion=operation_id),
                timeout=settings.grpc_timeout_seconds,
            )
        except grpc.RpcError as error:
            status = {
                grpc.StatusCode.NOT_FOUND: 404,
                grpc.StatusCode.INVALID_ARGUMENT: 422,
                grpc.StatusCode.FAILED_PRECONDITION: 409,
                grpc.StatusCode.DEADLINE_EXCEEDED: 504,
            }.get(error.code(), 503)
            raise HTTPException(status, "No se pudo completar la consulta gRPC") from error

    @app.get("/health", tags=["operación"])
    def health():
        return {"status": "ok", "shopify_mode": settings.shopify_mode}

    @app.get("/ready", tags=["operación"])
    def ready(request: Request):
        request.app.state.repository.health()
        try:
            response = request.app.state.sync.Health(pb.Vacio(), timeout=settings.grpc_timeout_seconds)
            if not response.ready:
                raise HTTPException(503, "Sincronización no preparada")
        except grpc.RpcError as error:
            raise HTTPException(503, "Servicio gRPC no disponible") from error
        return {"status": "ready"}

    @app.get("/api/v1/productos", tags=["productos"])
    def products(request: Request, limit: Limit = 50, offset: Offset = 0):
        return [json_row(r) for r in request.app.state.repository.products(limit, offset)]

    @app.get("/api/v1/productos/{id_producto}", tags=["productos"])
    def product(id_producto: Id, request: Request):
        return json_row(request.app.state.repository.product(id_producto))

    @app.get("/api/v1/productos/{id_producto}/historial", tags=["productos"])
    def history(id_producto: Id, request: Request, limit: Limit = 50, offset: Offset = 0):
        return [json_row(r) for r in request.app.state.repository.history(id_producto, limit, offset)]

    @app.put("/api/v1/productos/{id_producto}/precio", status_code=202, tags=["precios"])
    def price(
        id_producto: Id,
        body: PriceChange,
        request: Request,
        idempotency_key: Annotated[
            str,
            Header(alias="Idempotency-Key", min_length=1, max_length=100, pattern=r"^[A-Za-z0-9._:-]+$"),
        ],
    ):
        product, operation = request.app.state.repository.change_price(id_producto, idempotency_key, body)
        notification = "recibida"
        try:
            request.app.state.sync.SolicitarSincronizacion(
                pb.SolicitudOperacion(id_operacion=operation["id_operacion"]),
                timeout=settings.grpc_timeout_seconds,
            )
        except grpc.RpcError:
            # La transacción ya se confirmó. El outbox durable se recupera por polling.
            notification = "pendiente"
        return {
            "producto": json_row(product),
            "operacion": json_row(operation),
            "notificacion_grpc": notification,
        }

    @app.get("/api/v1/operaciones", tags=["sincronización"])
    def operations(request: Request, limit: Limit = 50, offset: Offset = 0):
        return [json_row(r) for r in request.app.state.repository.operations(limit, offset)]

    @app.get("/api/v1/operaciones/{id_operacion}", tags=["sincronización"])
    def operation(id_operacion: Id, request: Request):
        # Disponible para diagnóstico aunque el proceso gRPC se encuentre caído.
        return json_row(request.app.state.repository.operation(id_operacion))

    @app.get("/api/v1/operaciones/{id_operacion}/intentos", tags=["sincronización"])
    def attempts(id_operacion: Id, request: Request):
        return [json_row(r) for r in request.app.state.repository.attempts(id_operacion)]

    @app.post("/api/v1/operaciones/{id_operacion}/reconciliar", status_code=202, tags=["sincronización"])
    def reconcile(id_operacion: Id, request: Request):
        call(request.app.state.sync.ReconciliarOperacion, id_operacion)
        return json_row(request.app.state.repository.operation(id_operacion))

    @app.get("/api/v1/demo/storefront", tags=["demostración"])
    def remote_catalog():
        if settings.shopify_mode != "simulator":
            raise HTTPException(404, "Disponible solo con el simulador")
        try:
            with httpx.Client(timeout=3) as client:
                response = client.get(settings.simulator_url.rstrip("/") + "/api/catalog")
                response.raise_for_status()
                return response.json()
        except (httpx.HTTPError, ValueError) as error:
            raise HTTPException(503, "Simulador no disponible") from error

    @app.post("/api/v1/demo/fallo", tags=["demostración"])
    def inject_failure(body: dict):
        if settings.shopify_mode != "simulator":
            raise HTTPException(404, "Disponible solo con el simulador")
        try:
            with httpx.Client(timeout=3) as client:
                response = client.post(settings.simulator_url.rstrip("/") + "/control", json=body)
                if response.status_code == 422:
                    raise HTTPException(422, "Configuración de fallo inválida")
                response.raise_for_status()
                return response.json()
        except httpx.HTTPError as error:
            raise HTTPException(503, "Simulador no disponible") from error

    return app


app = create_app()
