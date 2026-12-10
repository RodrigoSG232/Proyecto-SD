# Contrato REST v1

Base `http://localhost:8000`. Precios y versiones se validan en servidor.
IDs y versiones PostgreSQL BIGINT se serializan como cadenas JSON; gRPC usa int64.
Dinero se recibe/devuelve como cadena decimal exacta con máximo NUMERIC(12,2).

| Método / ruta | Respuesta |
| --- | --- |
| GET /health | Liveness y modo de destino; no comprueba dependencias |
| GET /ready | Esquema/conexión PostgreSQL y servicio gRPC |
| GET /api/v1/productos?limit=50&offset=0 | Productos activos; limit entre 1 y 100 |
| GET /api/v1/productos/{id} | Producto con precios y versiones local/sincronizada |
| GET /api/v1/productos/{id}/historial | Historial descendente, con limit/offset |
| PUT /api/v1/productos/{id}/precio | Acepta cambio local y registra operación; HTTP 202 |
| GET /api/v1/operaciones | Últimas operaciones con limit/offset |
| GET /api/v1/operaciones/{id} | Estado persistido, disponible aunque gRPC esté caído |
| GET /api/v1/operaciones/{id}/intentos | Intentos de envío/reconciliación ordenados |
| POST /api/v1/operaciones/{id}/reconciliar | Agenda lectura de un resultado INCIERTO; HTTP 202 |

## Cambio de precio

Header obligatorio `Idempotency-Key`: 1–100 caracteres alfanuméricos o `._:-`.
Usar UUID y conservarlo para el reintento de la misma acción.

```json
{"precio_nuevo":"29.90","version_esperada":"1","motivo":"Ajuste de carta"}
```

Motivo opcional, máximo 1000 caracteres; se normalizan espacios extremos y vacío a null.
El precio admite cero y máximo 9999999999.99; se rechazan floats JSON, notación científica,
coma decimal, negativos y más de dos decimales. El mismo precio también crea una versión:
cada acción aceptada es un cambio auditable.

Respuesta 202:

```json
{
  "producto": {"id_producto":"1","precio_actual":"29.90","version_precio":"2"},
  "operacion": {"id_operacion":"1","id_producto":"1","precio_objetivo":"29.90","version":"2","estado":"PENDIENTE"},
  "notificacion_grpc":"recibida"
}
```

El ejemplo abrevia campos. La misma clave y contenido (producto, precio normalizado,
versión esperada, motivo normalizado) devuelve la misma operación aun después de cambios
posteriores. En ese caso `producto` refleja el estado actual y `operacion` el cambio original.

Una notificación gRPC fallida se informa como `notificacion_grpc: pendiente` manteniendo
202 porque el cambio ya se confirmó en PostgreSQL. El worker recupera el outbox por polling.
202 no significa que Shopify ya haya confirmado. GET operación permite seguir su estado.

## Errores

- 404: producto u operación inexistente.
- 409: versión esperada obsoleta, producto inactivo, clave reutilizada con otro contenido
  o reconciliación sobre una operación que no está INCIERTO.
- 422: entrada inválida, ID fuera de rango o header ausente.
- 503: persistencia o servicio gRPC no disponible en readiness/reconciliación.
- 504: deadline de una llamada gRPC de reconciliación.

Una respuesta fallida o timeout de un PUT no prueba que la transacción haya fallado:
reintentar exactamente el mismo cuerpo y clave. React conserva esa solicitud en sessionStorage
de la misma pestaña y bloquea otra edición hasta resolverla.

## Rutas de demostración

Solo en `SHOPIFY_MODE=simulator`: GET `/api/v1/demo/storefront` consulta el catálogo externo
simulado; POST `/api/v1/demo/fallo` prepara un fallo, por ejemplo:

```json
{"modo":"timeout_after","demora_segundos":6,"veces":1}
```

El simulador aplica fallos solo a mutaciones. Los controles se exponen únicamente para
el laboratorio local; no deben habilitarse en un despliegue público.
