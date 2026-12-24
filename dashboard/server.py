"""Dependency-free local dashboard for the SDN runtime-state contract."""

from __future__ import annotations

import argparse
import json
import time
import tempfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

HTML = Path(__file__).with_name("index.html").read_text(encoding="utf-8")


# Serve the dashboard, expose controller snapshots and pass validated local traffic commands to
# the studio worker.
class DashboardHandler(BaseHTTPRequestHandler):
    state_path: Path

    # Require a local browser origin and bounded JSON input before dispatching a traffic, link or
    # routing-policy control request.
    def do_POST(self):
        host = self.headers.get("Host")
        if (self.path != "/api/control" or not host or
                host.split(":")[0] not in ("localhost", "127.0.0.1") or
                self.headers.get("Origin") != "http://" + host or
                self.headers.get("Content-Type") != "application/json"):
            return self.send_error(403)
        try:
            from experiments.studio import request
            size = int(self.headers.get("Content-Length", 0))
            if not 0 < size <= 512:
                raise ValueError("Invalid request length")
            data = json.loads(self.rfile.read(size))
            if isinstance(data, dict) and data.get("action") == "policy":
                mode = data.get("mode")
                if mode not in ("baseline", "dynamic", "manual-s1", "manual-s2", "manual-s3"):
                    raise ValueError("Invalid policy")
                file = self.state_path.parent.parent / "logs/studio-mode"
                with tempfile.NamedTemporaryFile(mode="w", dir=file.parent, delete=False) as tmp:
                    tmp.write(mode)
                Path(tmp.name).replace(file)
                result = {"state": "Policy requested"}
            else:
                result = request(data)
        except (ValueError, OSError, AttributeError) as exc:
            result = {"error": str(exc)}
        payload = json.dumps(result).encode()
        self.send_response(400 if "error" in result else 200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    # Serve the HTML or most recent controller state. An old snapshot signals that the controller
    # is unavailable or has stopped updating.
    def do_GET(self) -> None:  # noqa: N802
        parsed = urlparse(self.path)
        if parsed.path == "/":
            payload, content_type = HTML.encode("utf-8"), "text/html; charset=utf-8"
        elif parsed.path == "/api/state":
            try:
                with self.state_path.open("rb") as stream:
                    import os
                    data = json.load(stream)
                    if time.time() - os.fstat(stream.fileno()).st_mtime > 5:
                        data = {"controller": {"healthy": False}, "network": {"counts": {}}}
                    payload = json.dumps(data).encode()
            except (OSError, ValueError):
                payload = b'{"controller":{"healthy":false},"network":{"counts":{}}}'
            content_type = "application/json"
        else:
            self.send_error(404)
            return
        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def log_message(self, format: str, *args: object) -> None:
        return


# Bind the threaded HTTP server so telemetry reads and browser control requests can be handled
# independently.
def serve(state_path: str | Path, host: str = "127.0.0.1", port: int = 8080) -> None:
    DashboardHandler.state_path = Path(state_path).expanduser().resolve()
    server = ThreadingHTTPServer((host, port), DashboardHandler)
    print(f"Dashboard listening at http://{host}:{port}", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


# Read the host, port and state-file arguments for the local dashboard process.
def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--state", default="results/runtime-state.json")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8080)
    args = parser.parse_args()
    serve(args.state, args.host, args.port)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
