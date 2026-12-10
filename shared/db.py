from pathlib import Path

import psycopg
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

TABLES = {"productos", "historial_precios", "operaciones_sync", "intentos_sync"}


def make_pool(url: str, *, schema: str = "public"):
    # schema solo se usa internamente y en tests; no viene de una solicitud HTTP.
    if not schema.replace("_", "").isalnum():
        raise ValueError("Schema inválido")
    return ConnectionPool(
        url,
        min_size=1,
        max_size=10,
        timeout=3,
        open=False,
        kwargs={
            "row_factory": dict_row,
            "connect_timeout": 5,
            "options": f"-c search_path={schema} -c statement_timeout=5000 -c lock_timeout=3000",
        },
    )


def schema_sql(schema: str = "public"):
    text = (Path(__file__).resolve().parents[1] / "database/schema.sql").read_text(encoding="utf-8-sig")
    # \restrict / \unrestrict son metacomandos de psql, no sentencias de servidor.
    text = "\n".join(line for line in text.splitlines() if not line.startswith("\\"))
    return text.replace("public.", f'"{schema}".')


def initialize(url: str):
    with psycopg.connect(url, connect_timeout=5) as connection:
        connection.execute("SELECT pg_advisory_xact_lock(724972)")
        present = {row[0] for row in connection.execute("SELECT tablename FROM pg_tables WHERE schemaname='public'")}
        if TABLES <= present:
            print("Las cuatro tablas ya existen; se conserva el esquema y los datos.")
            return
        if present:
            raise RuntimeError("La base no está vacía: revisar su esquema antes de inicializar")
        connection.execute(schema_sql())
        print("Creado el esquema exportado: cuatro tablas, identidades, claves e índices.")
