# Próximos incrementos

| Prioridad | Incremento | Criterio de aceptación |
| --- | --- | --- |
| 1 | Identidad y autorización | Un cliente solo puede consultar sus propios pedidos; pruebas de acceso denegado |
| 1 | Paginación Shopify | Recorrer cursores y limitar consultas; manejar throttling explícitamente |
| 1 | Catálogo e inventario | Documentar precio/stock y rechazar productos no disponibles según política |
| 2 | Estados de pedido | Transiciones válidas received → preparing → dispatched → delivered, con pruebas |
| 2 | Observabilidad | ID de correlación entre HTTP/gRPC y métricas de latencia y errores sin datos sensibles |
| 2 | Pruebas de fallos | Interrumpir servicio/base y mostrar recuperación sin duplicar pedidos |
| 3 | Persistir reintento del cliente | Recuperar clave y payload tras recargar el navegador, con política de expiración |
| 3 | Integración de órdenes Shopify | Definir consistencia eventual/outbox, reconciliación y compensaciones antes de mutaciones |
| 3 | Producción | TLS, identidad entre servicios, secrets, backups probados y despliegue separado |

Primera demostración sugerida: levantar el sistema, crear pedido desde React, mostrar el registro en PostgreSQL, reintentar con la misma clave y demostrar un fallo controlado del servicio gRPC.
