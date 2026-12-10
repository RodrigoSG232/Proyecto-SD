# El script incorpora la raíz al path antes de importar los módulos compartidos.
# ruff: noqa: E402
import argparse
import sys
from pathlib import Path

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root))

import httpx
import psycopg
from psycopg.rows import dict_row

from shared.db import initialize
from shared.settings import Settings

parser = argparse.ArgumentParser()
parser.add_argument("action", choices=["init", "seed-demo", "register-simulator"])
args = parser.parse_args()
settings = Settings()
url = settings.database_url.get_secret_value()
if args.action == "init":
    initialize(url)
elif args.action == "seed-demo":
    if settings.shopify_mode != "simulator":
        raise SystemExit("seed-demo requiere SHOPIFY_MODE=simulator")
    with psycopg.connect(url, connect_timeout=5) as connection:
        connection.execute((root / "database/seed.sql").read_text(encoding="utf-8"))
    print("Productos DEMO añadidos sin reemplazar los existentes")
else:
    if settings.shopify_mode != "simulator":
        raise SystemExit("Acción disponible solo en modo simulator")
    with psycopg.connect(url, row_factory=dict_row, connect_timeout=5) as connection:
        rows = connection.execute("SELECT * FROM productos WHERE activo ORDER BY id_producto").fetchall()
    data = [
        dict(
            id=r["shopify_variant_id"],
            product_id=r["shopify_product_id"],
            nombre=r["nombre"],
            price=format(r["precio_actual"], ".2f"),
            currency=r["moneda"].strip(),
        )
        for r in rows
    ]
    response = httpx.post(settings.simulator_url.rstrip("/") + "/control/variants", json=data, timeout=5)
    response.raise_for_status()
    print(f"Registrados {len(data)} productos SOLO en el simulador local")
