import logging
from contextlib import asynccontextmanager
from typing import Annotated
from uuid import UUID

import grpc
import httpx
from fastapi import FastAPI, Header, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, ConfigDict, Field, field_validator

from services.gateway.catalog import Catalog, CatalogError, Product
from shared.generated import orders_pb2 as pb
from shared.generated import orders_pb2_grpc as rpc
from shared.settings import Settings

logger = logging.getLogger(__name__)


class CartItem(BaseModel):
    model_config = ConfigDict(extra="forbid")
    product_id: str = Field(min_length=1, max_length=200)
    quantity: int = Field(ge=1, le=99, strict=True)


class CreateOrder(BaseModel):
    model_config = ConfigDict(extra="forbid")
    customer_name: str = Field(min_length=1, max_length=100)
    items: list[CartItem] = Field(min_length=1, max_length=50)

    @field_validator("customer_name")
    @classmethod
    def valid_name(cls, value):
        if not value.strip():
            raise ValueError("El nombre no puede estar vacío")
        return value.strip()


class OrderItemResponse(BaseModel):
    product_id: str
    title: str
    quantity: int
    unit_price_cents: int


class OrderResponse(BaseModel):
    id: UUID
    customer_name: str
    status: str
    currency: str
    total_cents: int
    items: list[OrderItemResponse]
    created_at: str


def order_dict(order):
    return dict(
        id=order.id,
        customer_name=order.customer_name,
        status=order.status,
        currency=order.currency,
        total_cents=order.total_cents,
        created_at=order.created_at,
        items=[
            dict(
                product_id=i.product_id,
                title=i.title,
                quantity=i.quantity,
                unit_price_cents=i.unit_price_cents,
            )
            for i in order.items
        ],
    )


def call_rpc(method, message, timeout):
    try:
        return method(message, timeout=timeout)
    except grpc.RpcError as error:
        codes = {
            grpc.StatusCode.NOT_FOUND: 404,
            grpc.StatusCode.INVALID_ARGUMENT: 422,
            grpc.StatusCode.ALREADY_EXISTS: 409,
            grpc.StatusCode.DEADLINE_EXCEEDED: 504,
            grpc.StatusCode.UNAVAILABLE: 503,
        }
        status = codes.get(error.code(), 502)
        detail = (
            error.details() if status in (404, 409, 422) else "Servicio de pedidos no disponible"
        )
        raise HTTPException(status, detail) from error


def create_app(settings: Settings | None = None):
    settings = settings or Settings()

    @asynccontextmanager
    async def lifespan(app):
        with httpx.Client(timeout=8, follow_redirects=False) as client:
            with grpc.insecure_channel(settings.grpc_target) as channel:
                app.state.catalog = Catalog(settings, client)
                app.state.orders = rpc.OrderServiceStub(channel)
                yield

    app = FastAPI(title="Chaski Food API", version="0.1.0", lifespan=lifespan)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_methods=["GET", "POST"],
        allow_headers=["Content-Type", "Idempotency-Key"],
    )

    @app.exception_handler(CatalogError)
    async def catalog_error(request: Request, error: CatalogError):
        from fastapi.responses import JSONResponse

        logger.warning("Error del catálogo: %s", error)
        return JSONResponse(status_code=502, content={"detail": str(error)})

    @app.get("/health", tags=["operación"])
    def health():
        return {"status": "ok", "catalog_mode": settings.catalog_mode}

    @app.get("/ready", tags=["operación"])
    def ready(request: Request):
        call_rpc(request.app.state.orders.Health, pb.Empty(), settings.grpc_timeout_seconds)
        return {"status": "ready"}

    @app.get("/api/products", response_model=list[Product], tags=["catálogo"])
    def products(request: Request):
        return request.app.state.catalog.products()

    @app.post("/api/orders", status_code=201, response_model=OrderResponse, tags=["pedidos"])
    def create_order(
        body: CreateOrder,
        request: Request,
        idempotency_key: Annotated[UUID, Header(alias="Idempotency-Key")],
    ):
        # El navegador nunca decide el precio ni la moneda persistidos.
        catalog = {p.id: p for p in request.app.state.catalog.products()}
        items, currencies, seen = [], set(), set()
        for item in body.items:
            product = catalog.get(item.product_id)
            if product is None:
                raise HTTPException(422, "Producto fuera del catálogo disponible")
            if item.product_id in seen:
                raise HTTPException(422, "No se permiten productos duplicados")
            seen.add(item.product_id)
            currencies.add(product.currency)
            items.append(
                pb.OrderItem(
                    product_id=product.id,
                    title=product.title,
                    quantity=item.quantity,
                    unit_price_cents=product.price_cents,
                )
            )
        if len(currencies) != 1:
            raise HTTPException(422, "El pedido debe usar una sola moneda")
        order = call_rpc(
            request.app.state.orders.CreateOrder,
            pb.CreateOrderRequest(
                idempotency_key=str(idempotency_key),
                customer_name=body.customer_name,
                currency=currencies.pop(),
                items=items,
            ),
            settings.grpc_timeout_seconds,
        )
        return order_dict(order)

    @app.get("/api/orders/{order_id}", response_model=OrderResponse, tags=["pedidos"])
    def get_order(order_id: UUID, request: Request):
        order = call_rpc(
            request.app.state.orders.GetOrder,
            pb.GetOrderRequest(id=str(order_id)),
            settings.grpc_timeout_seconds,
        )
        return order_dict(order)

    return app


app = create_app()
