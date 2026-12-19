from __future__ import annotations

import json
import tempfile
import threading
import unittest
from pathlib import Path
from urllib.request import urlopen

from dashboard.server import DashboardHandler, ThreadingHTTPServer
from experiments.traffic_manager import TrafficSession


class DashboardTests(unittest.TestCase):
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
            finally:
                server.shutdown()
                server.server_close()

    def test_traffic_session_records_cleanup_fields(self) -> None:
        session = TrafficSession("udp-1", "udp", "h1", "h2", 5201, "40M", 1.0, "out.json")
        session.exit_codes = [0, 0]
        self.assertEqual(session.exit_codes, [0, 0])
        self.assertIsNone(session.cleanup_error)


if __name__ == "__main__":
    unittest.main()
