import hashlib
import json
from uuid import uuid4

from psycopg.rows import dict_row
from psycopg.types.json import Jsonb
from psycopg_pool import ConnectionPool


class IdempotencyConflict(Exception):
    pass


class OrderRepository:
    def __init__(self, pool: ConnectionPool):
        self.pool = pool

    def health(self):
        with self.pool.connection() as connection:
            connection.execute("SELECT 1").fetchone()

    def get(self, order_id: str):
        with self.pool.connection() as connection:
            return connection.execute("SELECT * FROM orders WHERE id = %s", (order_id,)).fetchone()

    def create(self, key: str, customer: str, currency: str, items: list[dict]):
        # El orden de las líneas no cambia el significado de una solicitud.
        items = sorted(items, key=lambda item: item["product_id"])
        canonical = json.dumps([customer, currency, items], sort_keys=True, ensure_ascii=False)
        digest = hashlib.sha256(canonical.encode()).hexdigest()
        total = sum(item["quantity"] * item["unit_price_cents"] for item in items)
        with self.pool.connection() as connection:
            row = connection.execute(
                """INSERT INTO orders
                   (id, idempotency_key, request_hash, customer_name, currency, total_cents, items)
                   VALUES (%s, %s, %s, %s, %s, %s, %s)
                   ON CONFLICT (idempotency_key) DO NOTHING RETURNING *""",
                (uuid4(), key, digest, customer, currency, total, Jsonb(items)),
            ).fetchone()
            if row is None:
                row = connection.execute(
                    "SELECT * FROM orders WHERE idempotency_key = %s", (key,)
                ).fetchone()
                if row["request_hash"] != digest:
                    raise IdempotencyConflict("La clave ya corresponde a otro pedido")
            return row


def make_pool(database_url: str):
    return ConnectionPool(
        database_url,
        min_size=1,
        max_size=10,
        timeout=3,
        kwargs={
            "row_factory": dict_row,
            "connect_timeout": 5,
            "options": "-c statement_timeout=4000 -c lock_timeout=3000",
        },
        open=False,
    )
