import asyncio
from decimal import Decimal
from threading import Lock
from typing import Literal

from fastapi import FastAPI
from fastapi.responses import HTMLResponse, JSONResponse
from pydantic import BaseModel, Field


class Control(BaseModel):
    modo: Literal["ok", "error503", "throttle", "timeout_before", "timeout_after", "slow"] = "ok"
    demora_segundos: float = Field(default=5, ge=0, le=30)
    veces: int = Field(default=1, ge=0, le=20)


class Variant(BaseModel):
    id: str
    product_id: str
    nombre: str
    price: str = Field(pattern=r"^(0|[1-9]\d{0,9})(\.\d{1,2})?$")
    currency: str = Field(default="PEN", pattern=r"^[A-Z]{3}$")


def create_app():
    app = FastAPI(title="Simulador local Shopify GraphQL", version="0.2.0")
    lock = Lock()
    variants = {
        "gid://shopify/ProductVariant/900000011": {
            "id": "gid://shopify/ProductVariant/900000011",
            "product_id": "gid://shopify/Product/900000001",
            "nombre": "Lomo saltado DEMO",
            "price": "28.00",
            "currency": "PEN",
        },
        "gid://shopify/ProductVariant/900000012": {
            "id": "gid://shopify/ProductVariant/900000012",
            "product_id": "gid://shopify/Product/900000002",
            "nombre": "Ají de gallina DEMO",
            "price": "24.00",
            "currency": "PEN",
        },
    }
    state = {"modo": "ok", "demora_segundos": 5, "veces": 0, "writes": 0}
    app.state.variants, app.state.control, app.state.lock = variants, state, lock

    @app.get("/health")
    def health():
        return {"status": "ok", "type": "simulator"}

    @app.get("/api/catalog")
    def catalog():
        with lock:
            return [dict(v) for v in variants.values()]

    @app.get("/control")
    def control_status():
        with lock:
            return dict(state)

    @app.post("/control")
    def configure(body: Control):
        with lock:
            state.update(body.model_dump())
            return dict(state)

    @app.post("/control/variants")
    def register(items: list[Variant]):
        with lock:
            for item in items:
                variants[item.id] = item.model_dump()
        return {"registered": len(items)}

    @app.post("/graphql")
    async def graphql(body: dict):
        query, variables = body.get("query", ""), body.get("variables", {})
        if "mutation" not in query:
            with lock:
                variant = variants.get(variables.get("id"))
                return {
                    "data": {
                        "shop": {"currencyCode": variant["currency"] if variant else "PEN"},
                        "productVariant": (
                            {
                                "id": variant["id"],
                                "price": variant["price"],
                                "product": {"id": variant["product_id"]},
                            }
                            if variant
                            else None
                        ),
                    }
                }
        with lock:
            mode = state["modo"] if state["veces"] > 0 else "ok"
            delay = state["demora_segundos"]
            if state["veces"] > 0:
                state["veces"] -= 1
        if mode == "throttle":
            return JSONResponse(status_code=429, headers={"Retry-After": "1"}, content={"error": "rate_limit"})
        if mode == "error503":
            return JSONResponse(
                status_code=503,
                headers={"X-Chaski-Not-Applied": "true"},
                content={"error": "unavailable"},
            )
        if mode == "timeout_before":
            await asyncio.sleep(delay)
            return JSONResponse(
                status_code=503,
                headers={"X-Chaski-Not-Applied": "true"},
                content={"error": "no_effect"},
            )
        if mode == "slow":
            await asyncio.sleep(delay)
        updates, errors = [], []
        with lock:
            requested = variables.get("variants", [])
            for item in requested:
                variant = variants.get(item.get("id"))
                if not variant or variant["product_id"] != variables.get("productId"):
                    errors.append({"field": ["variants"], "message": "Variante no encontrada"})
                    break
                try:
                    amount = Decimal(item["price"])
                    if not amount.is_finite() or amount < 0:
                        raise ValueError()
                except (ValueError, KeyError, ArithmeticError):
                    errors.append({"field": ["price"], "message": "Precio inválido"})
                    break
                updates.append({"id": item["id"], "price": format(amount, ".2f")})
            if not errors:
                for item in updates:
                    variants[item["id"]]["price"] = item["price"]
                    state["writes"] += 1
        if mode == "timeout_after":
            await asyncio.sleep(delay)
        return {
            "data": {
                "productVariantsBulkUpdate": {
                    "productVariants": [] if errors else updates,
                    "userErrors": errors,
                }
            }
        }

    @app.get("/storefront", response_class=HTMLResponse)
    def storefront():
        return """<!doctype html><html lang="es"><meta charset="utf-8">
        <meta name="viewport" content="width=device-width,initial-scale=1">
        <title>Chaski Food · Tienda simulada</title><style>
        body{font:16px system-ui;background:#f5f2e8;color:#173d32;max-width:900px;margin:60px auto;padding:20px}
        h1{font-size:42px}article{border-top:1px solid #ccd0bd;padding:20px 0;
        display:flex;justify-content:space-between}
        small{color:#66715f}strong{font-size:22px}</style>
        <small>SIMULADOR LOCAL · SIN PAGOS NI TIENDA REAL</small><h1>Chaski Food</h1>
        <p>Precios recibidos por GraphQL. Esta vista se actualiza cada segundo.</p><div id="catalog"></div>
        <script>async function load(){try{const r=await fetch('/api/catalog');const items=await r.json();
        const root=document.getElementById('catalog');root.replaceChildren();for(const i of items){
        const row=document.createElement('article');const title=document.createElement('span');
        title.textContent=i.nombre;const price=document.createElement('strong');
        price.textContent=i.currency+' '+i.price;row.append(title,price);root.append(row);}}
        catch(e){document.getElementById('catalog').textContent='Simulador no disponible';}}
        load();setInterval(load,1000);</script></html>"""

    return app


app = create_app()
