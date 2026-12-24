from __future__ import annotations

import json
import os
import tempfile
import threading
import unittest
from pathlib import Path
from urllib.request import urlopen

from dashboard.server import DashboardHandler, ThreadingHTTPServer
from experiments.traffic_manager import TrafficManager, TrafficSession
from unittest.mock import Mock


# Check the dashboard API contract and ensure traffic primitives track and clean up their
# subprocesses.
class DashboardTests(unittest.TestCase):
    # Both the HTML and JSON endpoints should respond, while old state must be marked unhealthy.
    def test_dashboard_serves_state_and_html(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            state = Path(directory) / "state.json"
            state.write_text(json.dumps({"controller": {"active_policy": "dynamic"}}), encoding="utf-8")
            DashboardHandler.state_path = state
            server = ThreadingHTTPServer(("127.0.0.1", 0), DashboardHandler)
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                base = f"http://127.0.0.1:{server.server_port}"
                self.assertIn("SDN Campus Dashboard", urlopen(base + "/").read().decode())
                payload = json.loads(urlopen(base + "/api/state").read())
                self.assertEqual(payload["controller"]["active_policy"], "dynamic")
                os.utime(state, (1, 1))
                self.assertFalse(json.load(urlopen(base + "/api/state"))["controller"]["healthy"])
            finally:
                server.shutdown()
                server.server_close()

    # A completed probe should release its file handles without terminating other programs in the
    # host namespace.
    def test_completed_process_is_reaped_without_namespace_kills(self):
        with tempfile.TemporaryDirectory() as directory:
            network = Mock()
            child = network.get.return_value.popen.return_value
            child.poll.return_value = 0
            manager = TrafficManager(network, directory)
            session = manager.start_ping("h1", "h13")
            manager.refresh()
            self.assertEqual(session.exit_codes, [0])
            self.assertFalse(manager.handles)
            network.get.return_value.cmd.assert_not_called()

    # UDP must forward -u to iPerf3. TCP uses the default transport while retaining its configured
    # pacing rate.
    def test_iperf_transport_flags(self):
        with tempfile.TemporaryDirectory() as directory:
            network = Mock()
            host = network.get.return_value
            host.IP.return_value = "10.0.0.13"
            host.pid = 42
            host.popen.return_value.poll.return_value = 0
            manager = TrafficManager(network, directory)
            tcp = manager.start_tcp("h1", "h13", "940K", 20, 5305)
            tcp_command = host.popen.call_args.args[0]
            self.assertEqual(tcp.kind, "tcp")
            self.assertNotIn("-u", tcp_command)
            self.assertIn("940K", tcp_command)
            udp = manager.start_udp("h1", "h13", "940K", 20, 5306)
            udp_command = host.popen.call_args.args[0]
            self.assertEqual(udp.kind, "udp")
            self.assertIn("-u", udp_command)
            manager.refresh()

    def test_traffic_session_records_cleanup_fields(self) -> None:
        session = TrafficSession("udp-1", "udp", "h1", "h2", 5201, "40M", 1.0, "out.json")
        session.exit_codes = [0, 0]
        self.assertEqual(session.exit_codes, [0, 0])
        self.assertIsNone(session.cleanup_error)


if __name__ == "__main__":
    unittest.main()
