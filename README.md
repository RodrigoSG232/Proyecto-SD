# Chaski Food

Base académica para **Sistemas Distribuidos**: catálogo de comida y registro de pedidos con Python 3.13, FastAPI, gRPC, PostgreSQL 18, React + TypeScript y Shopify GraphQL Admin API.

El flujo implementado permite consultar productos, armar un carrito, registrar un pedido y consultar su estado. El modo `demo` funciona sin cuenta Shopify. Los pedidos se guardan en PostgreSQL; no hay cobros, reservas de inventario ni envíos a Shopify.

## Arquitectura

```mermaid
flowchart LR
    UI[React · localhost:5173] -->|HTTP JSON| API[FastAPI · localhost:8000]
    API -->|gRPC · contrato v1| ORD[Servicio de pedidos · 50051 interno]
    ORD -->|SQL transaccional| DB[(PostgreSQL 18)]
    API -->|HTTPS GraphQL · solo lectura| SHOP[Shopify Admin API]
```

| Directorio | Responsabilidad |
| --- | --- |
| `frontend/` | Catálogo, carrito, confirmación y consulta de pedidos |
| `services/gateway/` | HTTP, validación, catálogo y traducción de errores gRPC |
| `services/orders/` | Servicio gRPC y persistencia de pedidos |
| `shared/` | Configuración y clientes generados |
| `proto/` | Contrato público entre servicios |
| `db/migrations/` | Migraciones SQL versionadas y verificadas por checksum |
| `tests/` | Pruebas unitarias y de integración con PostgreSQL y gRPC reales |
| `.github/` | CI y plantillas para issues y pull requests |
| `docs/` | Decisiones, colaboración y próximos incrementos |

## Inicio rápido con Docker

Requisitos: Git y Docker Desktop con Docker Compose v2 y contenedores Linux. Los puertos 5173, 8000 y 5432 deben estar disponibles; puedes cambiar `POSTGRES_PORT` si ya usas 5432.

En PowerShell, desde esta carpeta:

```powershell
Copy-Item .env.example .env
# Edita .env y cambia POSTGRES_PASSWORD; actualiza también DATABASE_URL.
docker compose up --build --wait
```

Abre [Chaski Food](http://localhost:5173), [Swagger](http://localhost:8000/docs) o [readiness](http://localhost:8000/ready).

```powershell
docker compose logs -f gateway orders
docker compose down
```

`down` conserva el volumen. No uses `down -v` si deseas conservar los pedidos. PostgreSQL 18 monta su volumen en `/var/lib/postgresql`, según la [imagen oficial](https://hub.docker.com/_/postgres). Compose es un entorno de desarrollo, con puertos publicados solo en loopback.

## Desarrollo local en Windows

Requisitos: Python 3.13, [uv](https://docs.astral.sh/uv/getting-started/installation/), Node.js 24 LTS y PostgreSQL **18**. Ejecuta:

```powershell
.\scripts\bootstrap.ps1
```

El script conserva `.env` si ya existe, instala los lockfiles y genera los stubs gRPC. Si PowerShell bloquea scripts, puedes ejecutar los comandos equivalentes:

```powershell
Copy-Item .env.example .env  # Solo si aún no existe
uv sync --frozen
uv run --frozen python scripts/generate_proto.py
npm --prefix frontend ci
```

Crea un usuario y una base propios en PostgreSQL 18 con pgAdmin o `psql`; no reutilices la base `postgres`. Por ejemplo, como administrador en una sesión SQL:

```sql
CREATE ROLE chaski LOGIN PASSWORD 'reemplaza_esta_clave';
CREATE DATABASE chaski_food OWNER chaski;
```

Configura `DATABASE_URL` en `.env`, usando una contraseña codificada como URL si incluye caracteres especiales. Confirma que `SELECT version();` indica PostgreSQL 18. Ejecuta la migración:

```powershell
uv run --frozen python -m services.orders.migrate
```

Abre **tres terminales** en la raíz del repositorio:

```powershell
# Terminal 1: pedidos
uv run --frozen python -m services.orders.server
```

```powershell
# Terminal 2: API
uv run --frozen uvicorn services.gateway.main:app --reload --host 127.0.0.1 --port 8000
```

```powershell
# Terminal 3: React
npm --prefix frontend run dev
```

`GRPC_BIND=127.0.0.1:50051` es el valor local. Compose configura `0.0.0.0:50051` dentro de la red privada sin publicar ese puerto. No cambies la dirección local a una interfaz pública.

## Shopify GraphQL

1. Obtén acceso autorizado a una tienda de desarrollo e instala una app con permiso `read_products`.
2. Obtén un token Admin API por el flujo de autenticación de esa app. No es un token Storefront. Sigue la [documentación oficial de autenticación](https://shopify.dev/docs/api/admin-graphql/latest#authentication).
3. Configura `.env`:

```dotenv
CATALOG_MODE=shopify
SHOPIFY_SHOP=tu-tienda.myshopify.com
SHOPIFY_ADMIN_ACCESS_TOKEN=tu_token_privado
SHOPIFY_API_VERSION=2026-10
```

Reinicia el gateway; con Compose usa `docker compose up -d --force-recreate gateway`. El adaptador consulta las primeras **50 variantes** de productos activos y usa el precio de la tienda. La paginación, disponibilidad por mercado, inventario y monedas con precisión distinta a dos decimales quedan pendientes. Se rechazan precios gratuitos o superiores al límite del contrato. No se cambia silenciosamente a demo si Shopify falla. El token permanece en el servidor y nunca debe usar un prefijo `VITE_`.

La versión se fija explícitamente siguiendo el [versionado de Shopify](https://shopify.dev/docs/api/usage/versioning). Revisa la compatibilidad cada trimestre. La consulta se basa en [productVariants](https://shopify.dev/docs/api/admin-graphql/latest/queries/productVariants).

## API y prueba manual

| Método y ruta | Uso |
| --- | --- |
| `GET /health` | Liveness y modo del catálogo; no comprueba dependencias |
| `GET /ready` | Comprueba gRPC y conexión de pedidos a PostgreSQL; no Shopify |
| `GET /api/products` | Catálogo demo o Shopify |
| `POST /api/orders` | Crear pedido, requiere header UUID `Idempotency-Key` |
| `GET /api/orders/{uuid}` | Consultar pedido persistido |

```powershell
$headers = @{ 'Idempotency-Key' = [guid]::NewGuid().ToString() }
$body = @{ customer_name = 'Ana'; items = @(@{ product_id = 'demo-lomo'; quantity = 2 }) } | ConvertTo-Json -Depth 4
$pedido = Invoke-RestMethod http://localhost:8000/api/orders -Method Post -Headers $headers -ContentType 'application/json' -Body $body
$pedido
Invoke-RestMethod "http://localhost:8000/api/orders/$($pedido.id)"
# Repetir el mismo POST con la misma clave devuelve el mismo pedido.
```

El servidor obtiene precios del catálogo y calcula totales en centavos. La misma clave con un contenido diferente devuelve 409. Si cambia el precio en Shopify entre reintentos, también puede producirse 409; consulta el pedido por su UUID cuando ya lo tengas. La clave del frontend se conserva durante el reintento en la pestaña actual, hasta un éxito o un cambio de contenido; no sobrevive a una recarga. Errores gRPC se traducen a 404, 409, 422, 503 o 504 según corresponda. No hay reintentos automáticos de escritura.

## Pruebas y calidad

```powershell
.\scripts\check.ps1
# Para integración, usa una base de pruebas dedicada con permiso CREATE SCHEMA:
$env:TEST_DATABASE_URL = 'postgresql://chaski_test:clave@localhost:5432/chaski_test'
.\scripts\check.ps1 -Integration
```

Las pruebas de integración crean un schema aleatorio y lo eliminan al terminar; nunca apuntes `TEST_DATABASE_URL` a producción. Incluyen concurrencia de ocho solicitudes con la misma clave, persistencia, HTTP → gRPC → PostgreSQL y conflictos de idempotencia. Sin `TEST_DATABASE_URL`, pytest omite explícitamente esas pruebas. CI usa PostgreSQL 18 y además compila React y levanta Compose en Ubuntu. No requiere tokens Shopify: el adaptador se prueba con respuestas HTTP controladas.

Los stubs se generan a partir de `proto/orders.proto` y no se versionan. Regenera tras cada cambio del contrato. `uv.lock` y `frontend/package-lock.json` sí se versionan. Usa `uv sync --frozen` y `npm ci` para reproducir las versiones.

## Colaboración con GitHub

El Git existente se conserva. No se crea ni publica un repositorio remoto automáticamente. Para conectar uno **vacío**, revisa el contenido y luego:

```powershell
git status
git add .
git commit -m "chore: preparar base de Chaski Food"
# Si el equipo acuerda usar main:
git branch -M main
git remote add origin https://github.com/ORGANIZACION/chaski-food.git
git push -u origin main
```

No uses el comando `remote add` si ya tienes `origin`: revísalo con `git remote -v`. Si el remoto tiene commits, clónalo e integra los archivos mediante una rama y PR; evita `push --force`. Después, cada integrante trabaja en `feat/...`, `fix/...` o `docs/...` y abre un pull request hacia `main`. Ver [CONTRIBUTING.md](CONTRIBUTING.md) y [la guía GitHub](docs/github.md).

## Alcance y siguientes pasos

Es una base académica local. Aún faltan autenticación, autorización por cliente, TLS entre servicios, límites de tráfico, pagos, inventario, estados de cocina/reparto y despliegue productivo. CORS restringe navegadores; no autentica clientes. Quien conozca un UUID puede consultar ese pedido en este entorno. No usar datos personales reales ni exponer la aplicación a Internet antes de implementar esos controles.

Decisiones técnicas: [arquitectura](docs/architecture.md). Trabajo sugerido: [backlog](docs/backlog.md). Las fuentes oficiales usadas incluyen [FastAPI en contenedores](https://fastapi.tiangolo.com/deployment/docker/) y [Vite](https://vite.dev/guide/).
