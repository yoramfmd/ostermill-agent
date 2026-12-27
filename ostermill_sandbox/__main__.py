import argparse
import os

from .core import Settings
from .server import serve

parser = argparse.ArgumentParser(prog="python -m ostermill_sandbox", description="Run the Ostermill sandbox.")
parser.add_argument("--host", default="127.0.0.1")
parser.add_argument("--port", type=int, default=int(os.environ.get("PORT", "8000")))
args = parser.parse_args()
server = serve(Settings.from_env(), args.host, args.port)
print(f"Ostermill sandbox {server.RequestHandlerClass.app.agent.build_id} on http://{args.host}:{args.port}", flush=True)
try:
    server.serve_forever()
except KeyboardInterrupt:
    pass
