from psycopg_pool import ConnectionPool

from shared.models import PriceChange


class Missing(Exception):
    pass


class Conflict(Exception):
    pass


class Repository:
    def __init__(self, pool: ConnectionPool):
        self.pool = pool

    def health(self):
        with self.pool.connection() as c:
            # Además de conectividad, comprueba las cuatro relaciones necesarias.
            c.execute("SELECT 1 FROM productos LIMIT 1")
            c.execute("SELECT 1 FROM historial_precios LIMIT 1")
            c.execute("SELECT 1 FROM operaciones_sync LIMIT 1")
            c.execute("SELECT 1 FROM intentos_sync LIMIT 1")

    def products(self, limit=50, offset=0):
        with self.pool.connection() as c:
            return c.execute(
                "SELECT * FROM productos WHERE activo ORDER BY id_producto LIMIT %s OFFSET %s",
                (limit, offset),
            ).fetchall()

    def product(self, product_id):
        with self.pool.connection() as c:
            row = c.execute("SELECT * FROM productos WHERE id_producto=%s", (product_id,)).fetchone()
            if row is None:
                raise Missing("Producto no encontrado")
            return row

    def history(self, product_id, limit=50, offset=0):
        self.product(product_id)
        with self.pool.connection() as c:
            return c.execute(
                "SELECT * FROM historial_precios WHERE id_producto=%s ORDER BY version DESC LIMIT %s OFFSET %s",
                (product_id, limit, offset),
            ).fetchall()

    def operation(self, operation_id):
        with self.pool.connection() as c:
            row = c.execute(
                "SELECT * FROM operaciones_sync WHERE id_operacion=%s",
                (operation_id,),
            ).fetchone()
            if row is None:
                raise Missing("Operación no encontrada")
            return row

    def operations(self, limit=50, offset=0):
        with self.pool.connection() as c:
            return c.execute(
                "SELECT * FROM operaciones_sync ORDER BY id_operacion DESC LIMIT %s OFFSET %s",
                (limit, offset),
            ).fetchall()

    def attempts(self, operation_id):
        self.operation(operation_id)
        with self.pool.connection() as c:
            return c.execute(
                "SELECT * FROM intentos_sync WHERE id_operacion=%s ORDER BY numero_intento",
                (operation_id,),
            ).fetchall()

    def change_price(self, product_id: int, key: str, change: PriceChange):
        with self.pool.connection() as c:
            # Serializa la misma clave aun si llega concurrentemente para productos distintos.
            c.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s, 0))", ("key:" + key,))
            existing = c.execute(
                "SELECT o.*, h.motivo FROM operaciones_sync o JOIN historial_precios h "
                "ON h.id_producto=o.id_producto AND h.version=o.version "
                "WHERE o.clave_idempotencia=%s",
                (key,),
            ).fetchone()
            if existing:
                if (
                    existing["id_producto"] != product_id
                    or existing["precio_objetivo"] != change.amount
                    or existing["version"] != int(change.version_esperada) + 1
                    or existing["motivo"] != change.motivo
                ):
                    raise Conflict("La clave de idempotencia ya pertenece a otro cambio")
                existing.pop("motivo")
                product = c.execute("SELECT * FROM productos WHERE id_producto=%s", (product_id,)).fetchone()
                return product, existing
            product = c.execute(
                "SELECT * FROM productos WHERE id_producto=%s FOR UPDATE",
                (product_id,),
            ).fetchone()
            if product is None:
                raise Missing("Producto no encontrado")
            if not product["activo"]:
                raise Conflict("El producto está inactivo")
            if product["version_precio"] != int(change.version_esperada):
                raise Conflict("La versión cambió; recarga el producto antes de editar")
            version = product["version_precio"] + 1
            c.execute(
                "INSERT INTO historial_precios "
                "(id_producto, precio_anterior, precio_nuevo, version, motivo) VALUES (%s,%s,%s,%s,%s)",
                (product_id, product["precio_actual"], change.amount, version, change.motivo),
            )
            operation = c.execute(
                "INSERT INTO operaciones_sync "
                "(id_producto, clave_idempotencia, precio_objetivo, version) VALUES (%s,%s,%s,%s) "
                "RETURNING *",
                (product_id, key, change.amount, version),
            ).fetchone()
            product = c.execute(
                "UPDATE productos SET precio_actual=%s, version_precio=%s, updated_at=now() "
                "WHERE id_producto=%s RETURNING *",
                (change.amount, version, product_id),
            ).fetchone()
            return product, operation

    def schedule_reconciliation(self, operation_id):
        with self.pool.connection() as c:
            row = c.execute(
                "SELECT * FROM operaciones_sync WHERE id_operacion=%s FOR UPDATE",
                (operation_id,),
            ).fetchone()
            if row is None:
                raise Missing("Operación no encontrada")
            if row["estado"] != "INCIERTO":
                raise Conflict("Solo se reconcilian operaciones INCIERTO")
            return c.execute(
                "UPDATE operaciones_sync SET proximo_reintento=now(), updated_at=now() "
                "WHERE id_operacion=%s RETURNING *",
                (operation_id,),
            ).fetchone()

    def due(self):
        with self.pool.connection() as c:
            return [
                r["id_operacion"]
                for r in c.execute(
                    "SELECT id_operacion FROM operaciones_sync WHERE estado IN "
                    "('PENDIENTE','REINTENTO','INCIERTO','ENVIANDO') "
                    "AND proximo_reintento IS NOT NULL AND proximo_reintento<=now() "
                    "ORDER BY id_operacion LIMIT 50"
                ).fetchall()
            ]
