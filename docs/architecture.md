# Decisiones de arquitectura

## Límites de servicios

React consume HTTP JSON de FastAPI. El gateway consulta Shopify y valida IDs, cantidades y nombres; recupera precios del servidor. El servicio de pedidos recibe un snapshot por gRPC y es el único componente que accede a la base. El gateway no comparte conexiones ni consultas SQL.

`proto/orders.proto` es el contrato `chaski.orders.v1`. Hay un único servicio de dominio para mantener pequeña la primera entrega, con dos procesos backend independientes. Extraer catálogo a un servicio gRPC es un incremento posterior, no un requisito para demostrar comunicación distribuida.

## Consistencia y concurrencia

Cada pedido se inserta en una transacción PostgreSQL. Un índice único en la clave de idempotencia arbitra escrituras concurrentes. El hash de nombre, moneda e items ordenados detecta reutilización de clave con otro contenido. `INSERT ... ON CONFLICT DO NOTHING` seguido de lectura devuelve el pedido ganador. No hay transacción distribuida con Shopify: la consulta externa precede a la escritura local.

Los montos usan enteros en centavos, con límites por línea; no se usa float para dinero. El pedido conserva títulos y precios para que un cambio posterior del catálogo no modifique el histórico. Guardamos líneas como JSONB en esta primera versión; un modelo normalizado y reporting quedan como posibles extensiones.

## Fallos y límites

| Fallo | Comportamiento |
| --- | --- |
| gRPC caído / base inaccesible | HTTP 503; frontend muestra el error |
| Deadline gRPC | HTTP 504; reintento manual con la misma clave |
| Clave reutilizada con otro payload | HTTP 409 |
| Producto fuera del catálogo | HTTP 422; no se inserta |
| Shopify HTTP / GraphQL / versión distinta | HTTP 502, sin cambio automático a demo |
| Pedido inexistente | HTTP 404 |

gRPC tiene deadline configurable (5 s por defecto); HTTP Shopify usa timeout de 8 s. El pool limita espera a 3 s, SQL a 4 s y locks a 3 s. Los límites reducen bloqueos pero una cancelación del cliente no garantiza cancelar una transacción ya iniciada; por eso existe idempotencia. No se reintentan escrituras automáticamente ni se promete entrega exactamente una vez entre sistemas.

`/health` solo comprueba que el gateway responde. `/ready` verifica gRPC y `SELECT 1`; no garantiza schema, catálogo ni inventario. Migraciones se ejecutan antes del servicio en Compose. Los logs no deben incluir tokens ni URLs de conexión.

## Seguridad y datos

Compose publica solo interfaces loopback. gRPC está dentro de la red de Compose; localmente escucha en loopback. El token Admin API solo existe en backend. El dominio Shopify se valida para restringir el destino HTTP y no se siguen redirecciones. No hay autenticación implementada; la separación de servicios y CORS no sustituyen controles de acceso.

La lista de productos Shopify está limitada a 50 variantes activas, sin validación de stock o mercado. Los pedidos locales no son órdenes de Shopify y no generan pagos. Falta una estrategia de saga/outbox antes de agregar cobros o sincronización de órdenes reales.
