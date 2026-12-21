"""One bounded traffic session, accessible only by the local lab user."""
import json
import os
import socket
import tempfile
import threading
import time
from contextlib import contextmanager
from pathlib import Path
from experiments.traffic_manager import TrafficManager

SOCKET = "/run/sdn-campus-studio.sock"


def validate(data):
    if not isinstance(data, dict) or data.get("action") not in ("start", "stop", "status"):
        raise ValueError("Unknown action")
    if data["action"] == "start":
        for field, limit in [("src", 15), ("dst", 15), ("rate", 5000), ("seconds", 60)]:
            if type(data.get(field)) is not int or not 1 <= data[field] <= limit:
                raise ValueError("Invalid " + field)
        if data["src"] == data["dst"]:
            raise ValueError("Choose different hosts")
    return data


def request(data):
    with socket.socket(socket.AF_UNIX) as client:
        client.settimeout(6)
        client.connect(SOCKET)
        client.sendall(json.dumps(validate(data)).encode())
        client.shutdown(socket.SHUT_WR)
        return json.load(client.makefile())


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
            session = None
            status = {"state": "Idle"}
            while not done.is_set():
                traffic.refresh()
                if session:
                    if session.running and time.monotonic() > deadline:
                        traffic.stop_all()
                    if not session.running:
                        status["state"] = "Finished" if session.exit_codes == [0, 0] else "Interrupted"
                        try:
                            status["bps"] = json.loads(Path(session.output_path).read_text())["end"]["sum"]["bits_per_second"]
                        except (OSError, ValueError, KeyError):
                            pass
                        session = None
                try:
                    conn, _ = server.accept()
                except TimeoutError:
                    continue
                with conn:
                    conn.settimeout(2)
                    try:
                        data = validate(json.loads(conn.makefile("rb").read(1024)))
                        if data["action"] == "stop":
                            traffic.stop_all()
                            session = None
                            status = {"state": "Stopped"}
                        elif data["action"] == "start":
                            if session:
                                raise ValueError("Stop current traffic first")
                            seconds = data["seconds"]
                            session = traffic.start_udp("h%d" % data["src"], "h%d" % data["dst"],
                                                        "%dK" % data["rate"], seconds, 5305)
                            deadline = time.monotonic() + seconds + 6
                            status = dict(data, state="Running", until=time.time()+seconds)
                        reply = status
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

