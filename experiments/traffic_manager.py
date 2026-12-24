"""Bounded traffic-session management inside Mininet host namespaces."""

from __future__ import annotations

import itertools
import os
import signal
import time
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any


# Protocol, host pair, rate and timestamps identify the run. Exit codes and cleanup details
# distinguish a completed transfer from an interrupted session.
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
    exit_codes: list[int | None] | None = None
    cleanup_error: str | None = None


# Own iPerf3 and ping processes and their log files. Cleanup targets their process groups rather
# than unrelated Mininet processes.
class TrafficManager:
    def __init__(self, network: Any, output_directory: str | Path) -> None:
        self.network = network
        self.output_directory = Path(output_directory)
        self.output_directory.mkdir(parents=True, exist_ok=True)
        self.sessions: dict[str, TrafficSession] = {}
        self.processes: dict[str, list[Any]] = {}
        self.handles: dict[str, list[Any]] = {}
        self._counter = itertools.count(1)

    # Request a paced datagram transfer. UDP uses the iPerf3 -u flag and can report packet loss at
    # the receiver.
    def start_udp(self, source_name: str, destination_name: str, rate: str, duration: int, port: int, dscp: int = 0) -> TrafficSession:
        return self._start_iperf("udp", source_name, destination_name, rate, duration, port, dscp)

    # Request a paced TCP transfer. iPerf3 defaults to TCP when -u is absent, and TCP adapts to
    # congestion and retransmits missing bytes.
    def start_tcp(self, source_name: str, destination_name: str, rate: str, duration: int, port: int, dscp: int = 0) -> TrafficSession:
        return self._start_iperf("tcp", source_name, destination_name, rate, duration, port, dscp)

    # Start the one-shot server in the destination namespace, then start the client in the source
    # namespace on the reserved port.
    def _start_iperf(self, protocol: str, source_name: str, destination_name: str,
                     rate: str, duration: int, port: int, dscp: int) -> TrafficSession:
        session_id = f"{protocol}-{next(self._counter)}"
        source, destination = self.network.get(source_name), self.network.get(destination_name)
        if dscp:
            # Prime the class-specific rules before iPerf's connection handshake.
            for _ in range(3):
                probe = source.popen(["ping", "-Q", str(dscp << 2), "-c", "1",
                                      "-w", "1", destination.IP()],
                                     mncmd=["mnexec", "-a", str(source.pid)],
                                     stdout=-3, stderr=-3)
                if probe.wait() == 0:
                    break
            else:
                raise RuntimeError("No reply on the marked path. Check host discovery and links.")
        server_path = self.output_directory / f"{session_id}-server.json"
        client_path = self.output_directory / f"{session_id}-client.json"
        server_handle = server_path.open("w", encoding="utf-8")
        client_handle = client_path.open("w", encoding="utf-8")
        server = destination.popen(
            ["iperf3", "-s", "--one-off", "-p", str(port), "--json"],
            stdout=server_handle,
            stderr=server_handle,
            # Python owns the session. mnexec -d would fork away from Popen.
            mncmd=["mnexec", "-a", str(destination.pid)],
            start_new_session=True,
        )
        time.sleep(0.2)
        client = source.popen(
            [
                "iperf3", "-c", destination.IP(), *(["-u"] if protocol == "udp" else []),
                "-b", rate, "-t", str(duration),
                "-p", str(port), "--json", *(["--dscp", str(dscp)] if dscp else []),
            ],
            stdout=client_handle,
            stderr=client_handle,
            # Python owns the session. mnexec -d would fork away from Popen.
            mncmd=["mnexec", "-a", str(source.pid)],
            start_new_session=True,
        )
        session = TrafficSession(
            session_id, protocol, source_name, destination_name, port, rate, time.monotonic(), str(client_path)
        )
        self.sessions[session_id] = session
        self.processes[session_id] = [client, server]
        self.handles[session_id] = [client_handle, server_handle]
        return session

    # Run a bounded connectivity probe in the source namespace for experiment and failure checks.
    def start_ping(
        self,
        source_name: str,
        destination_name: str,
        interval: float = 0.05,
        count: int = 200,
    ) -> TrafficSession:
        session_id = f"ping-{next(self._counter)}"
        source, destination = self.network.get(source_name), self.network.get(destination_name)
        output_path = self.output_directory / f"{session_id}.txt"
        handle = output_path.open("w", encoding="utf-8")
        process = source.popen(
            ["ping", "-n", "-c", str(count), "-i", str(interval), destination.IP()],
            stdout=handle,
            stderr=handle,
            # Python owns the session. mnexec -d would fork away from Popen.
            mncmd=["mnexec", "-a", str(source.pid)],
            start_new_session=True,
        )
        session = TrafficSession(
            session_id, "ping", source_name, destination_name, None, None, time.monotonic(), str(output_path)
        )
        self.sessions[session_id] = session
        self.processes[session_id] = [process]
        self.handles[session_id] = [handle]
        return session

    # Wait for each owned process to exit by the common deadline, then record exit codes and
    # release the output files.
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
        session = self.sessions[session_id]
        session.running = False
        session.exit_codes = [process.poll() for process in processes]
        self._close_handles(session_id)

    # Send SIGTERM to the processes owned by this session and escalate only if an owned process
    # fails to exit.
    def stop(self, session_id: str) -> None:
        session = self.sessions.get(session_id)
        errors: list[str] = []
        for process in self.processes.get(session_id, []):
            if process.poll() is None:
                try:
                    os.killpg(process.pid, signal.SIGTERM)
                except (AttributeError, ProcessLookupError, PermissionError, OSError):
                    try:
                        process.send_signal(signal.SIGTERM)
                    except Exception as exc:  # pragma: no cover - defensive cleanup
                        errors.append(str(exc))
        for process in self.processes.get(session_id, []):
            try:
                process.wait(timeout=1)
            except Exception:
                try:
                    os.killpg(process.pid, signal.SIGKILL)
                except (AttributeError, ProcessLookupError, PermissionError, OSError):
                    try:
                        process.kill()
                    except Exception as exc:  # pragma: no cover - defensive cleanup
                        errors.append(str(exc))
                try:
                    process.wait(timeout=1)
                except Exception as exc:
                    errors.append(str(exc))
        if session is not None:
            session.running = False
            session.exit_codes = [process.poll() for process in self.processes.get(session_id, [])]
            session.cleanup_error = "; ".join(errors) or None
        self._close_handles(session_id)

    # Clean up the remaining sessions when the lab is stopping.
    def stop_all(self) -> None:
        for session_id in list(self.sessions):
            if self.sessions[session_id].running:
                self.stop(session_id)

    def refresh(self) -> None:
        """Synchronize session running flags with child process state."""
        for session_id, processes in self.processes.items():
            if self.sessions[session_id].running and processes and all(process.poll() is not None for process in processes):
                self.wait(session_id, timeout=0)

    # Close both client and server output files once their session has been reaped.
    def _close_handles(self, session_id: str) -> None:
        for handle in self.handles.pop(session_id, []):
            if not handle.closed:
                handle.close()

    # Expose the session records without including live process or file handle objects.
    def serialize(self) -> list[dict[str, Any]]:
        return [asdict(item) for item in self.sessions.values()]

    # Return only processes still running, which makes cleanup checks straightforward.
    def active_pids(self) -> list[int]:
        return [
            process.pid
            for processes in self.processes.values()
            for process in processes
            if process.poll() is None
        ]
