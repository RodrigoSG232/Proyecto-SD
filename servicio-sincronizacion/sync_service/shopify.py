from decimal import Decimal, InvalidOperation

import httpx

from shared.settings import Settings

READ = """query ChaskiVariant($id: ID!) {
  shop { currencyCode }
  productVariant(id: $id) { id price product { id } }
}"""
WRITE = """mutation ChaskiPrice($productId: ID!, $variants: [ProductVariantsBulkInput!]!) {
  productVariantsBulkUpdate(productId: $productId, variants: $variants, allowPartialUpdates: false) {
    productVariants { id price }
    userErrors { field message }
  }
}"""


class RemoteFailure(Exception):
    def __init__(self, message, *, code="REMOTE_ERROR", retry=False, uncertain=False, retry_after=0):
        super().__init__(message)
        self.code, self.retry, self.uncertain = code, retry, uncertain
        self.retry_after = retry_after


class ShopifyAdapter:
    def __init__(self, settings: Settings, client: httpx.Client):
        self.settings, self.client = settings, client
        self.url = (
            settings.simulator_url.rstrip("/") + "/graphql"
            if settings.shopify_mode == "simulator"
            else f"https://{settings.shopify_shop}/admin/api/{settings.shopify_api_version}/graphql.json"
        )

    def request(self, query, variables):
        headers = {}
        if self.settings.shopify_mode == "shopify":
            headers["X-Shopify-Access-Token"] = self.settings.shopify_admin_access_token.get_secret_value()
        try:
            response = self.client.post(self.url, json={"query": query, "variables": variables}, headers=headers)
        except (httpx.ConnectTimeout, httpx.ConnectError) as error:
            raise RemoteFailure("No se pudo conectar al destino", code="CONNECT", retry=True) from error
        except httpx.TimeoutException as error:
            raise RemoteFailure(
                "Timeout: el resultado remoto puede haberse aplicado",
                code="TIMEOUT",
                uncertain=True,
            ) from error
        except httpx.HTTPError as error:
            raise RemoteFailure(
                "Conexión interrumpida; resultado desconocido", code="NETWORK", uncertain=True
            ) from error
        try:
            delay = min(300, max(0, float(response.headers.get("Retry-After", "0"))))
        except ValueError:
            delay = 0
        if response.status_code == 429:
            raise RemoteFailure("Límite de solicitudes", code="429", retry=True, retry_after=delay)
        if response.status_code >= 500:
            # Solo el simulador puede afirmar explícitamente que NO aplicó la petición.
            known_not_applied = (
                self.settings.shopify_mode == "simulator" and response.headers.get("X-Chaski-Not-Applied") == "true"
            )
            raise RemoteFailure(
                "Error remoto 5xx",
                code=str(response.status_code),
                retry=known_not_applied,
                uncertain=not known_not_applied,
            )
        if response.status_code >= 300:
            raise RemoteFailure("Solicitud rechazada por el destino", code=str(response.status_code))
        actual = response.headers.get("X-Shopify-API-Version")
        if actual and actual != self.settings.shopify_api_version:
            raise RemoteFailure("La versión de API respondió con otro contrato", code="VERSION", uncertain=True)
        try:
            payload = response.json()
            errors = payload.get("errors")
            if errors:
                if all(e.get("extensions", {}).get("code") == "THROTTLED" for e in errors):
                    raise RemoteFailure("Shopify GraphQL limitado", code="THROTTLED", retry=True)
                raise RemoteFailure("Shopify devolvió errores GraphQL", code="GRAPHQL", uncertain=True)
            return payload["data"]
        except (ValueError, KeyError, TypeError) as error:
            raise RemoteFailure("Respuesta remota inválida", code="INVALID_RESPONSE", uncertain=True) from error

    def read(self, product):
        try:
            data = self.request(READ, {"id": product["shopify_variant_id"]})
            variant = data["productVariant"]
            if variant is None:
                raise RemoteFailure("Variante no encontrada en el destino", code="NOT_FOUND")
            if variant["product"]["id"] != product["shopify_product_id"]:
                raise RemoteFailure("La variante no pertenece al producto configurado", code="PRODUCT_ID")
            if data["shop"]["currencyCode"] != product["moneda"].strip():
                raise RemoteFailure("La moneda de la tienda no coincide con el producto", code="CURRENCY")
            price = Decimal(variant["price"])
            if not price.is_finite() or price < 0 or price != price.quantize(Decimal("0.01")):
                raise ValueError("Precio inválido")
            return price
        except RemoteFailure:
            raise
        except (ValueError, KeyError, TypeError, InvalidOperation) as error:
            raise RemoteFailure("Datos de variante inválidos", code="INVALID_VARIANT") from error

    def write(self, product, price):
        if self.settings.shopify_mode == "shopify" and product["categoria"] == "DEMO":
            raise RemoteFailure("Un producto DEMO solo se envía al simulador", code="DEMO_PRODUCT")
        # Valida moneda y relación producto/variante antes de cualquier mutación.
        try:
            self.read(product)
        except RemoteFailure as error:
            if error.uncertain:
                raise RemoteFailure(
                    "No se pudo validar la variante; aún no se envió la mutación",
                    code=error.code,
                    retry=True,
                ) from error
            raise
        try:
            data = self.request(
                WRITE,
                {
                    "productId": product["shopify_product_id"],
                    "variants": [{"id": product["shopify_variant_id"], "price": format(price, ".2f")}],
                },
            )
            result = data["productVariantsBulkUpdate"]
            if result["userErrors"]:
                # No guardar mensajes arbitrarios del proveedor (podrían contener datos sensibles).
                raise RemoteFailure("Shopify rechazó el cambio de precio", code="USER_ERRORS")
            variants = result["productVariants"]
            if (
                len(variants) != 1
                or variants[0]["id"] != product["shopify_variant_id"]
                or Decimal(variants[0]["price"]) != price
            ):
                raise RemoteFailure("Confirmación de precio inconsistente", code="MISMATCH", uncertain=True)
            return {"id": variants[0]["id"], "price": format(price, ".2f")}
        except RemoteFailure:
            raise
        except (ValueError, KeyError, TypeError, InvalidOperation) as error:
            raise RemoteFailure(
                "Confirmación de actualización inválida", code="INVALID_RESPONSE", uncertain=True
            ) from error
