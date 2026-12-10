"""Arranca cada proceso desde la raíz: uv run python scripts/run.py precios|sync|simulator."""

import argparse
import sys
from pathlib import Path

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root))
parser = argparse.ArgumentParser()
parser.add_argument("service", choices=["precios", "sync", "simulator"])
parser.add_argument("--host", default="127.0.0.1")
parser.add_argument("--port", type=int)
args = parser.parse_args()
if args.service == "sync":
    sys.path.insert(0, str(root / "servicio-sincronizacion"))
    from sync_service.server import main

    main()
else:
    import uvicorn

    folder, target, port = (
        ("servicio-precios", "app.main:app", 8000)
        if args.service == "precios"
        else ("simulador-shopify", "simulator.main:app", 9000)
    )
    sys.path.insert(0, str(root / folder))
    uvicorn.run(target, host=args.host, port=args.port or port)
