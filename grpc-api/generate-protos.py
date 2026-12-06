from pathlib import Path
import re
import subprocess
import sys

root = Path(__file__).resolve().parents[1]
protos = root / "grpc-api"
files = [str(protos / f"{name}.proto") for name in ("auth", "server", "user")]
go_out = root / "golang-client/grpc/proto"
python_out = root / "python-client/wyron_client/wyron_proto"

subprocess.run(
    [
        sys.executable, "-m", "grpc_tools.protoc", f"-I{protos}",
        f"--go_out={go_out}", "--go_opt=paths=source_relative",
        f"--go-grpc_out={go_out}", "--go-grpc_opt=paths=source_relative",
        f"--python_out={python_out}", f"--grpc_python_out={python_out}", *files,
    ],
    check=True,
)

for generated in python_out.glob("*_pb2_grpc.py"):
    source = generated.read_text(encoding="utf-8")
    source = re.sub(r"^import (\w+_pb2) as ", r"from . import \1 as ", source, flags=re.MULTILINE)
    generated.write_text(source, encoding="utf-8")
