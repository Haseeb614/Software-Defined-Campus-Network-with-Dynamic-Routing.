"""Bounded traffic-session management inside Mininet host namespaces."""

from __future__ import annotations

import itertools
import signal
import time
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any


@dataclass
class TrafficSession:
    session_id: str
    kind: str
    source: str
    destination: str
    port: int | None
    offered_rate: str | None
    started_at: float
    output_path: str
    running: bool = True


class TrafficManager:
    def __init__(self, network: Any, output_directory: str | Path) -> None:
        self.network = network
        self.output_directory = Path(output_directory)
        self.output_directory.mkdir(parents=True, exist_ok=True)
        self.sessions: dict[str, TrafficSession] = {}
        self.processes: dict[str, list[Any]] = {}
        self.handles: dict[str, list[Any]] = {}
        self._counter = itertools.count(1)

    def start_udp(self, source_name: str, destination_name: str, rate: str, duration: int, port: int) -> TrafficSession:
        session_id = f"udp-{next(self._counter)}"
        source, destination = self.network.get(source_name), self.network.get(destination_name)
        server_path = self.output_directory / f"{session_id}-server.json"
        client_path = self.output_directory / f"{session_id}-client.json"
        server_handle = server_path.open("w", encoding="utf-8")
        client_handle = client_path.open("w", encoding="utf-8")
        server = destination.popen(
            ["iperf3", "-s", "-1", "-p", str(port), "--json"], stdout=server_handle, stderr=server_handle
        )
        time.sleep(0.2)
        client = source.popen(
            [
                "iperf3", "-c", destination.IP(), "-u", "-b", rate, "-t", str(duration),
                "-p", str(port), "--json",
            ],
            stdout=client_handle,
            stderr=client_handle,
        )
        session = TrafficSession(
            session_id, "udp", source_name, destination_name, port, rate, time.monotonic(), str(client_path)
        )
        self.sessions[session_id] = session
        self.processes[session_id] = [client, server]
        self.handles[session_id] = [client_handle, server_handle]
        return session

    def start_ping(self, source_name: str, destination_name: str, interval: float = 0.05) -> TrafficSession:
        session_id = f"ping-{next(self._counter)}"
        source, destination = self.network.get(source_name), self.network.get(destination_name)
        output_path = self.output_directory / f"{session_id}.txt"
        handle = output_path.open("w", encoding="utf-8")
        process = source.popen(
            ["ping", "-n", "-i", str(interval), destination.IP()], stdout=handle, stderr=handle
        )
        session = TrafficSession(
            session_id, "ping", source_name, destination_name, None, None, time.monotonic(), str(output_path)
        )
        self.sessions[session_id] = session
        self.processes[session_id] = [process]
        self.handles[session_id] = [handle]
        return session

    def wait(self, session_id: str, timeout: float | None = None) -> None:
        processes = self.processes.get(session_id, [])
        deadline = None if timeout is None else time.monotonic() + timeout
        for process in processes:
            remaining = None if deadline is None else max(0.0, deadline - time.monotonic())
            try:
                process.wait(timeout=remaining)
            except Exception:
                self.stop(session_id)
                break
        self.sessions[session_id].running = False
        self._close_handles(session_id)

    def stop(self, session_id: str) -> None:
        for process in self.processes.get(session_id, []):
            if process.poll() is None:
                process.send_signal(signal.SIGINT)
        for process in self.processes.get(session_id, []):
            try:
                process.wait(timeout=1)
            except Exception:
                process.kill()
                try:
                    process.wait(timeout=1)
                except Exception:
                    pass
        if session_id in self.sessions:
            self.sessions[session_id].running = False
        self._close_handles(session_id)

    def stop_all(self) -> None:
        for session_id in list(self.sessions):
            if self.sessions[session_id].running:
                self.stop(session_id)

    def _close_handles(self, session_id: str) -> None:
        for handle in self.handles.pop(session_id, []):
            if not handle.closed:
                handle.close()

    def serialize(self) -> list[dict[str, Any]]:
        return [asdict(item) for item in self.sessions.values()]
