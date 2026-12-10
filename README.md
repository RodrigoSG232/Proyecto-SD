# Chaski Food · Gestión de precios y sincronización

Proyecto de Sistemas Distribuidos para actualizar precios locales y reflejarlos en Shopify.
Python 3.13, FastAPI, gRPC/Protobuf, PostgreSQL 18, React/TypeScript y Shopify GraphQL Admin API.

```text
React → REST/JSON → Catálogo y Precios → gRPC → Sincronización → GraphQL → Shopify / Simulador
                          ↕                       ↕
                  PostgreSQL 18: productos, historial_precios, operaciones_sync, intentos_sync
```

La corrección reemplaza el dominio de pedidos por el de precios. El esquema de
`database/schema.sql` es el exportado por Rodrigo desde PostgreSQL 18.4, sin datos,
propietarios ni privilegios. La base anterior de pedidos se conserva en el historial Git
y en un respaldo local; sus endpoints y migraciones ya no se usan.

## Qué funciona

- Catálogo local, edición de precio con versión esperada e historial.
- Cambio de producto + historial + operación pendiente en una sola transacción.
- Clave de idempotencia: repetir el mismo cambio devuelve la misma operación; otro contenido da 409.
- Notificación real por gRPC y recuperación por polling de operaciones guardadas en PostgreSQL.
- Adaptador GraphQL de lectura y actualización de precios; modo simulador predeterminado.
- Reintentos acotados con backoff, serialización de workers por producto y descarte de versiones obsoletas.
- Resultado incierto tras timeout: reconciliación por lectura antes de permitir escrituras siguientes.
- React muestra precio local/confirmado, versiones, historial, operaciones e intentos.
- Simulador HTTP independiente con storefront y fallos configurables.

## Estructura y responsables

| Directorio | Responsable | Función |
| --- | --- | --- |
| `servicio-precios/app/` | Rodrigo | REST/FastAPI y orquestación del cambio local |
| `servicio-sincronizacion/sync_service/engine.py`, `server.py` | Angel | gRPC, outbox, orden y recuperación |
| `servicio-sincronizacion/sync_service/shopify.py`, `simulador-shopify/` | Dante | Adaptador GraphQL y simulador |
| `frontend/` | Max | Interfaz de precios y seguimiento |
| `database/`, `shared/db.py`, `shared/repository.py`, `tests/` | Cristian, con revisión del equipo | Persistencia y pruebas |
| `contracts/`, `docs/` | Los cinco | Contratos compartidos y arquitectura |

## Inicio local en Windows

Requisitos: PostgreSQL **18** funcionando, Python 3.13, uv y Node.js 24 LTS.
Desde la raíz del repositorio:

```powershell
.\scripts\bootstrap.ps1
```

Ese script conserva `.env` si ya existe, instala las versiones fijadas y genera protobuf.
Alternativa sin ejecutar scripts PowerShell:

```powershell
uv sync --frozen
uv run --frozen python scripts/generate_proto.py
npm --prefix frontend ci
```

Si no tienes `.env`, copia `.env.example`. Configura `DATABASE_URL` con tu usuario,
contraseña y puerto reales. Si la contraseña contiene caracteres reservados, codifícalos
en la URL. El usuario `chaski` de la plantilla es solo un ejemplo.

Para probar sin modificar Shopify:

```dotenv
SHOPIFY_MODE=simulator
SIMULATOR_URL=http://127.0.0.1:9000
GRPC_TARGET=127.0.0.1:50051
GRPC_BIND=127.0.0.1:50051
```

`CATALOG_MODE` pertenecía al prototipo anterior: ahora se utiliza `SHOPIFY_MODE`.
El `.env` real y sus credenciales no se versionan ni se reemplazan al aplicar la corrección.

### Si ya tienes las cuatro tablas

Usa tu `chaski_food` existente. No necesitas recrearla ni ejecutar la antigua migración de pedidos.
`manage_db.py init` reconoce las cuatro tablas y conserva el esquema existente.

### Si eres un compañero con una base nueva

Crea primero una base vacía `chaski_food` en tu PostgreSQL 18, con tu propio usuario.
Configura su URL y ejecuta:

```powershell
uv run --frozen python scripts/manage_db.py init
```

El comando importa el esquema solo si la base está vacía; rechaza una base con objetos
ajenos o un esquema parcial. No elimina tablas ni datos. También puedes restaurar el SQL
original con `psql -v ON_ERROR_STOP=1 -d chaski_food -f database/schema.sql` usando tus
credenciales. El archivo incluye metacomandos `\restrict` de psql: no pegarlo completo
en Query Tool como si fueran sentencias SQL de servidor.

Para añadir dos productos sintéticos sin reemplazar los existentes:

```powershell
uv run --frozen python scripts/manage_db.py seed-demo
```

Abre **cuatro terminales** desde la raíz:

```powershell
# 1. Destino externo simulado
uv run --frozen python scripts/run.py simulator
```

```powershell
# 2. Worker y servidor gRPC
uv run --frozen python scripts/run.py sync
```

```powershell
# 3. API pública de precios
uv run --frozen python scripts/run.py precios
```

```powershell
# 4. Interfaz
npm --prefix frontend run dev
```

Abre [React](http://localhost:5173), [Swagger](http://localhost:8000/docs) y
[la tienda simulada](http://localhost:9000/storefront). Los productos DEMO ya existen en
el simulador. Para registrar allí tus otros productos locales, sin contactar a Shopify:

```powershell
uv run --frozen python scripts/manage_db.py register-simulator
```

El simulador guarda su catálogo en memoria: reiniciarlo reinicia su estado remoto.
Si lo reinicias durante una prueba, vuelve a registrar los productos o reinicia el escenario.

## Shopify real

El responsable del adaptador configura localmente:

```dotenv
SHOPIFY_MODE=shopify
SHOPIFY_SHOP=tu-tienda.myshopify.com
SHOPIFY_ADMIN_ACCESS_TOKEN=tu_token_admin_privado
SHOPIFY_API_VERSION=2026-10
```

La app debe estar autorizada para consultar productos y actualizar variantes (`write_products`).
Los GIDs de producto/variante y la moneda de `productos` deben corresponder a esa tienda.
Los productos de categoría `DEMO` se rechazan en el adaptador real. Los cambios en este
modo sí modifican la tienda: usar productos de prueba acordados entre integrantes.

El adaptador consulta `productVariant`, valida producto/moneda y actualiza mediante
`productVariantsBulkUpdate`. No importa automáticamente el catálogo ni crea productos.
El token solo se envía al dominio Shopify configurado, nunca al simulador ni a React.
Las credenciales no se guardan en respuestas ni en la colección Postman.
Fuentes: [mutación de variantes](https://shopify.dev/docs/api/admin-graphql/latest/mutations/productVariantsBulkUpdate),
[consulta de variante](https://shopify.dev/docs/api/admin-graphql/latest/queries/productVariant).

## Alternativa con Docker Compose

Requiere Docker Desktop con contenedores Linux; no es necesario para el inicio local.
Copia/configura `.env`, usa `SHOPIFY_MODE=simulator` y ejecuta:

```powershell
docker compose up --build -d
docker compose logs -f precios sync
docker compose exec precios python scripts/manage_db.py seed-demo
```

Compose crea una base separada en el volumen `precios_data`, no utiliza la instalación
PostgreSQL de Windows. Cambia `POSTGRES_PORT` si 5432 ya está ocupado. Para registrar
otros productos en el simulador usa `docker compose exec precios python scripts/manage_db.py register-simulator`.

```powershell
docker compose down
```

El volumen persiste. No usar `down -v` si deseas conservarlo. El volumen anterior de pedidos
no se reutiliza. Los puertos publicados están limitados a loopback; gRPC queda interno.

## API, contratos y pruebas

Ver [contrato REST](contracts/rest.md), [protobuf](contracts/precios.proto) y la
[colección Postman](contracts/Chaski-Food.postman_collection.json).

```powershell
.\scripts\check.ps1
# Pruebas reales de PostgreSQL + gRPC + simulador HTTP en una base dedicada:
$env:TEST_DATABASE_URL = 'postgresql://USUARIO:CLAVE@localhost:5432/chaski_test'
.\scripts\check.ps1 -Integration
```

Las pruebas crean y eliminan schemas aleatorios dentro de la base de pruebas. No apuntar
`TEST_DATABASE_URL` a una base productiva. Sin esa variable, las pruebas de integración se
omiten explícitamente. CI usa PostgreSQL 18 y no requiere credenciales Shopify.

Guía de fallo y reintento: [demostración](docs/demostracion.md).
Arquitectura, secuencia y límites: [docs/arquitectura.md](docs/arquitectura.md).
Coordinación: [CONTRIBUTING.md](CONTRIBUTING.md) y [reparto](docs/equipo.md).

## Límites

Prototipo local académico, sin autenticación ni autorización por usuario. No exponer a
Internet. CORS no sustituye autenticación. No hay pagos, pedidos, impuestos, inventario
ni sincronización de productos nuevos. Los precios se expresan con dos decimales.
Un resultado `INCIERTO` no confirmado bloquea cambios posteriores: después del máximo
automático permite solicitar otra lectura de reconciliación, pero no reenvía a ciegas.
No se garantiza exactamente una ejecución remota ni protección frente a escritores
externos en Shopify; ver los límites de consistencia en la documentación de arquitectura.
