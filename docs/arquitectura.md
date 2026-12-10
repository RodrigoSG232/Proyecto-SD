# Arquitectura implementada

Servicios separados, comunicación síncrona REST/gRPC y procesamiento de salida asíncrono
mediante un outbox en PostgreSQL. Monorepo y despliegue local, con esquema compartido por
ser la base académica existente. No es un sistema de pedidos.

```mermaid
flowchart LR
  UI[React: gestión de precios] -->|REST JSON| REST[FastAPI: catálogo y precios]
  REST -->|gRPC Protobuf| SYNC[Sincronización: servidor y worker]
  REST -->|Transacción local| PG[(PostgreSQL 18)]
  SYNC -->|Lee operaciones y registra intentos| PG
  SYNC -->|GraphQL HTTPS| SHOP[Shopify Admin API]
  SYNC -->|GraphQL HTTP local| SIM[Simulador y storefront]
```

## Límites de responsabilidad

REST valida precio, versión y clave. En una transacción crea historial/operación y cambia
producto. Sincronización es responsable del envío, los intentos y los campos confirmados.
`shared/repository.py` documenta el acceso coordinado a las cuatro tablas; no hay broker
externo. La operación persistida es la fuente durable y la notificación gRPC reduce
latencia. El polling permite recuperar trabajo aunque esa notificación falle.

## Secuencia con timeout después del efecto

```mermaid
sequenceDiagram
  participant U as React
  participant R as API REST
  participant D as PostgreSQL
  participant G as Servicio gRPC y worker
  participant S as Shopify o simulador
  U->>R: PUT precio, versión esperada, clave
  R->>D: BEGIN + lock + historial + operación + producto
  D-->>R: COMMIT
  R->>G: SolicitarSincronizacion(id_operacion)
  G-->>R: Operación persistida
  R-->>U: 202 + id_operacion
  G->>D: Reclamar producto y registrar intento ENVIANDO
  G->>S: GraphQL: actualizar precio
  Note over S: Se aplica el precio pero se demora la respuesta
  S--xG: Timeout
  G->>D: Guardar INCIERTO
  Note over G,D: Bloquear escrituras posteriores del mismo producto
  G->>S: GraphQL: consultar precio
  S-->>G: Precio objetivo confirmado
  G->>D: SINCRONIZADO + versión confirmada
  U->>R: GET operación
  R-->>U: Estado confirmado
```

## Idempotencia y concurrencia

Un advisory lock transaccional por clave serializa solicitudes duplicadas, incluso si
reutilizan la clave para productos distintos. La igualdad se comprueba con operación e
historial persistidos; no hace falta añadir columnas al esquema existente. UNIQUE sigue
siendo la defensa de integridad. Un row lock y versión esperada evitan lost updates.

Un advisory lock de sesión por producto serializa workers entre procesos durante el HTTP
externo, sin mantener una transacción SQL abierta. Antes de enviar se descartan operaciones
cuya versión es menor que la local actual. Un resultado ENVIANDO abandonado tras caída se
trata como incierto y se consulta; no se repite automáticamente una mutación desconocida.

## Reintentos y reconciliación

429/THROTTLED, fallos de conexión antes de envío y 503 del simulador que afirma no haber
aplicado el cambio son reintentables, con backoff y Retry-After. Un timeout de lectura o
5xx real puede tener efecto remoto: pasa a INCIERTO. También se pasa a INCIERTO ante
confirmación inconsistente o fallo inesperado después de comenzar.

INCIERTO y ENVIANDO previos bloquean escrituras nuevas de ese producto. La reconciliación
solo lee; confirma si coincide el precio objetivo. Después del máximo de intentos se
detienen las consultas automáticas y el operador puede pedir otra lectura desde React.
Si no coincide, conserva INCIERTO: requiere verificar qué ocurrió, no reenvío a ciegas.
Una avería después de la validación previa pero antes del envío puede resolverse de forma
conservadora con una inspección manual. Los intentos se registran antes de cada acción.

## Límites de consistencia

Shopify no comparte transacción con PostgreSQL. El precio es eventualmente consistente;
202 solo confirma el cambio local. El protocolo asume que estos workers son los únicos
escritores para los productos de prueba. La consulta de precio no es un fencing token
remoto ni prueba general de que ya no hay peticiones arbitrariamente retrasadas. Lecturas
remotas obsoletas o cambios externos requieren auditoría/reconciliación adicional.
No se promete exactamente una ejecución remota ni serialización absoluta frente a otros
clientes de Shopify. Las pruebas demuestran duplicados locales, orden bajo workers
coordinados y los fallos reproducibles del simulador.

## Operación y seguridad

`/health` comprueba el proceso; `/ready` valida tablas/conectividad y gRPC. Timeouts y
máximo de intentos están en `.env.example`. SQL tiene límites de espera y consulta.
No hay autenticación: todos los servicios y controles deben permanecer locales. El token
Admin API solo existe en backend, nunca se envía a React ni al simulador. Las respuestas
remotas guardadas están reducidas a ID/precio/confirmación, sin headers ni secretos.
