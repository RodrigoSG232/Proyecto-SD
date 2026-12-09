"""Migraciones SQL versionadas, transaccionales y serializadas por advisory lock."""

import hashlib
from pathlib import Path

import psycopg

from shared.settings import Settings


def migrate(database_url: str) -> None:
    directory = Path(__file__).resolve().parents[2] / "db" / "migrations"
    with psycopg.connect(database_url, connect_timeout=5) as connection:
        connection.execute("SELECT pg_advisory_xact_lock(724971)")
        connection.execute("""
            CREATE TABLE IF NOT EXISTS schema_migrations (
                version TEXT PRIMARY KEY,
                checksum CHAR(64) NOT NULL,
                applied_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
        """)
        for path in sorted(directory.glob("*.sql")):
            sql = path.read_text(encoding="utf-8")
            checksum = hashlib.sha256(sql.encode()).hexdigest()
            row = connection.execute(
                "SELECT checksum FROM schema_migrations WHERE version = %s", (path.name,)
            ).fetchone()
            if row:
                if row[0] != checksum:
                    raise RuntimeError(f"Migración aplicada modificada: {path.name}")
                continue
            connection.execute(sql)
            connection.execute(
                "INSERT INTO schema_migrations (version, checksum) VALUES (%s, %s)",
                (path.name, checksum),
            )
            print(f"Aplicada {path.name}")


if __name__ == "__main__":
    migrate(Settings().database_url)
