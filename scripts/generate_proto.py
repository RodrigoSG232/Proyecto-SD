from pathlib import Path

from grpc_tools import protoc

root = Path(__file__).resolve().parents[1]
output = root / "shared/generated"
output.mkdir(parents=True, exist_ok=True)
result = protoc.main(
    [
        "grpc_tools.protoc",
        f"-I{root / 'contracts'}",
        f"--python_out={output}",
        f"--grpc_python_out={output}",
        str(root / "contracts/precios.proto"),
    ]
)
if result:
    raise SystemExit(result)
stub = output / "precios_pb2_grpc.py"
stub.write_text(
    stub.read_text(encoding="utf-8").replace("import precios_pb2 as", "from shared.generated import precios_pb2 as"),
    encoding="utf-8",
)
print("Contrato de precios generado")
