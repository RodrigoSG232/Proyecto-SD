"""Genera stubs sin modificar el contrato; ejecutar desde la raíz."""

from pathlib import Path

from grpc_tools import protoc

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "shared" / "generated"
OUTPUT.mkdir(parents=True, exist_ok=True)
result = protoc.main(
    [
        "grpc_tools.protoc",
        f"-I{ROOT / 'proto'}",
        f"--python_out={OUTPUT}",
        f"--grpc_python_out={OUTPUT}",
        str(ROOT / "proto" / "orders.proto"),
    ]
)
if result:
    raise SystemExit(result)
# protoc usa imports absolutos; los stubs viven dentro de shared.generated.
stub = OUTPUT / "orders_pb2_grpc.py"
stub.write_text(
    stub.read_text(encoding="utf-8").replace(
        "import orders_pb2 as", "from shared.generated import orders_pb2 as"
    ),
    encoding="utf-8",
)
print("Contrato generado en shared/generated")
