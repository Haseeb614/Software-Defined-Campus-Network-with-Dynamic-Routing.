"""Concurrent bounded traffic sessions, accessible only by the local lab user."""
import json
import os
import socket
import tempfile
import threading
import time
from contextlib import contextmanager
from pathlib import Path
from routing.classes import MARKS
from experiments.traffic_manager import TrafficManager

SOCKET = "/run/sdn-campus-studio.sock"
MAX_STREAMS = 9
MAX_SECONDS = 400


def validate(data):
    if not isinstance(data, dict) or data.get("action") not in ("start", "stop", "status", "link"):
        raise ValueError("Unknown action")
    if data["action"] == "link":
        if data.get("state") not in ("down", "up") or any(
            type(data.get(k)) is not int or data[k] not in (1, 2, 3, 4, 5, 6, 8)
            for k in ("a", "b")
        ) or data["a"] == data["b"]:
            raise ValueError("Choose a campus switch link")
    if data["action"] == "start":
        for field, limit in [("src", 15), ("dst", 15), ("rate", 5000), ("seconds", MAX_SECONDS)]:
            if type(data.get(field)) is not int or not 1 <= data[field] <= limit:
                raise ValueError("Invalid " + field)
        if data.get("service", "default") not in tuple(MARKS):
            raise ValueError("Unknown service")
        if data["src"] == data["dst"]:
            raise ValueError("Choose different hosts")
    if "id" in data and not isinstance(data["id"], str):
        raise ValueError("Invalid stream ID")
    return data


def request(data):
    with socket.socket(socket.AF_UNIX) as client:
        client.settimeout(6)
        client.connect(SOCKET)
        client.sendall(json.dumps(validate(data)).encode())
        client.shutdown(socket.SHUT_WR)
        return json.load(client.makefile())


class Streams:
    def __init__(self, traffic):
        self.traffic = traffic
        self.active = {}
        self.history = []
        self.failed = set()

    def finish(self, sid, state):
        row = self.active.pop(sid)
        row["state"] = state
        try:
            path = Path(self.traffic.sessions[sid].output_path)
            row["bps"] = json.loads(path.read_text())["end"]["sum"]["bits_per_second"]
        except (OSError, KeyError, ValueError, TypeError):
            pass
        self.history = [row, *self.history[:MAX_STREAMS-1]]

    def refresh(self):
        self.traffic.refresh()
        for sid, row in list(self.active.items()):
            session = self.traffic.sessions[sid]
            if session.running and time.monotonic() > session.started_at + row["seconds"] + 6:
                self.traffic.stop(sid)
            if not session.running:
                self.finish(sid, "Finished" if session.exit_codes == [0, 0] else "Interrupted")

    def handle(self, data):
        validate(data)
        self.refresh()
        if data["action"] == "link":
            pair = tuple(sorted((data["a"], data["b"])))
            net = self.traffic.network
            a, b = (net.get(f"s{i}") for i in pair)
            ports = a.connectionsTo(b)
            if not ports:
                raise ValueError("These switches are not directly connected")
            net.configLinkStatus(a.name, b.name, data["state"])
            self.failed.add(pair)
            if any(port.isUp() != (data["state"] == "up") for port in ports[0]):
                raise ValueError("Link change incomplete. Restore the link and retry.")
            if data["state"] == "up":
                self.failed.discard(pair)
        if data["action"] == "stop":
            ids = [data["id"]] if "id" in data else list(self.active)
            for sid in ids:
                if sid in self.active:
                    self.traffic.stop(sid)
                    self.finish(sid, "Stopped")
        if data["action"] == "start":
            if len(self.active) >= MAX_STREAMS:
                raise ValueError(f"Limit of {MAX_STREAMS} streams reached")
            service = data.get("service", "default")
            if any((r["src"], r["dst"], r["service"]) == (data["src"], data["dst"], service) for r in self.active.values()):
                raise ValueError("That pair is running. Choose another pair.")
            used = {r["port"] for r in self.active.values()}
            port = next(p for p in range(5305, 5305 + MAX_STREAMS) if p not in used)
            session = self.traffic.start_udp("h%d" % data["src"], "h%d" % data["dst"],
                                             "%dK" % data["rate"], data["seconds"], port, dscp=MARKS[service])
            row = {k: data[k] for k in ("src", "dst", "rate", "seconds")}
            self.active[session.session_id] = dict(row, service=service, id=session.session_id, port=port,
                                                   state="Running", until=time.time()+data["seconds"])
        return {"state": "Running" if self.active else "Idle",
                "failed": sorted(self.failed), "streams": list(self.active.values()), "history": self.history}


@contextmanager
def serve(network):
    done = threading.Event()
    with tempfile.TemporaryDirectory() as directory, socket.socket(socket.AF_UNIX) as server:
        Path(SOCKET).unlink(missing_ok=True)
        server.bind(SOCKET)
        os.chmod(SOCKET, 0o600)
        os.chown(SOCKET, int(os.environ["SUDO_UID"]), -1)
        server.listen()
        server.settimeout(0.4)
        traffic = TrafficManager(network, directory)

        def work():
            streams = Streams(traffic)
            while not done.is_set():
                streams.refresh()
                try:
                    conn, _ = server.accept()
                except TimeoutError:
                    continue
                with conn:
                    conn.settimeout(2)
                    try:
                        data = validate(json.loads(conn.makefile("rb").read(1024)))
                        reply = streams.handle(data)
                    except Exception as exc:
                        reply = {"error": str(exc)}
                    try:
                        conn.sendall(json.dumps(reply).encode())
                    except OSError:
                        pass

        thread = threading.Thread(target=work, daemon=True)
        thread.start()
        try:
            yield
        finally:
            done.set()
            thread.join(6)
            traffic.stop_all()
            Path(SOCKET).unlink(missing_ok=True)

