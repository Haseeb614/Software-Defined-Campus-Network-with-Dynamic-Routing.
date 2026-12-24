import os
import unittest
from unittest.mock import patch
import networkx as nx

from experiments.studio import Streams, validate
from unittest.mock import Mock
import time
from routing.baseline import ManualPolicy
from topology.config_loader import campus_profile
from topology.topology_validator import validate_topology


# Check traffic controls, supported transports, parallel sessions and class-specific routes
# without running Mininet.
class StudioTests(unittest.TestCase):
    # Track each disabled link separately so restoring one connection leaves other failures
    # intact.
    def test_multiple_outages(self):
        traffic = Mock()
        traffic.network.get.return_value.connectionsTo.return_value = [(Mock(), Mock())]
        pool = Streams(traffic)
        for a, b in [(1, 4), (2, 4)]:
            for port in traffic.network.get.return_value.connectionsTo.return_value[0]:
                port.isUp.return_value = False
            pool.handle(dict(action="link", a=a, b=b, state="down"))
        self.assertEqual(pool.handle(dict(action="status"))["failed"], [(1, 4), (2, 4)])
        for port in traffic.network.get.return_value.connectionsTo.return_value[0]:
            port.isUp.return_value = True
        self.assertEqual(pool.handle(dict(action="link", a=4, b=1, state="up"))["failed"], [(2, 4)])

    # Check the configured department layout and link capacities used by the live studio
    # experiments.
    @patch.dict(os.environ, CAMPUS_PROFILE="studio")
    def test_expanded_campus(self):
        config = campus_profile("configs/campus_network.yaml")
        self.assertEqual(validate_topology(config, require_campus=True)["links"], 30)
        for kind, rates in {"core": [5]*3, "host": [10]*15, "uplink": [1]*4 + [2]*8}.items():
            self.assertEqual(sorted(l["bandwidth_mbps"] for l in config["links"] if l["kind"] == kind), rates)
        self.assertEqual(len({h["segment"] for h in config["hosts"]}), 4)
        self.assertFalse(any(h["switch"] == "s7" for h in config["hosts"]))

    def test_link_control(self):
        for a, b in [(1, 7), (1, 1), ("h1", 2), (True, 2)]:
            with self.assertRaises(ValueError):
                validate(dict(action="link", a=a, b=b, state="down"))

    def test_manual_fallback(self):
        graph = nx.DiGraph([(4, 1), (1, 8), (4, 3), (3, 8)])
        policy = ManualPolicy(3)
        self.assertEqual(policy.calculate(graph, 4, 8).path, (4, 3, 8))
        graph.remove_edge(3, 8)
        self.assertEqual(policy.calculate(graph, 4, 8).path, (4, 1, 8))

    def test_controls(self):
        data = dict(action="start", src=1, dst=13, rate=940, seconds=20)
        self.assertEqual(validate(data), data)
        self.assertEqual(validate(data | {"seconds": 400})["seconds"], 400)
        with self.assertRaises(ValueError):
            validate(data | {"seconds": 401})
        for invalid in [dict(service="unknown"), dict(src=13), dict(dst=16), dict(rate=5001), dict(seconds=-1), dict(action="other")]:
            with self.assertRaises(ValueError):
                validate(data | invalid)

    # Allow a TCP and UDP stream to share an address pair and report the TCP receiver's measured
    # rate.
    def test_mixed_protocols_and_tcp_results(self):
        import json
        import tempfile
        from pathlib import Path
        traffic = Mock()
        traffic.sessions = {}
        with tempfile.TemporaryDirectory() as directory:
            result = Path(directory) / "tcp.json"
            result.write_text(json.dumps({"end": {"sum_sent": {"bits_per_second": 950000, "retransmits": 2},
                                                    "sum_received": {"bits_per_second": 900000}}}))
            traffic.start_udp.return_value = traffic.sessions["udp-1"] = Mock(
                session_id="udp-1", running=True, started_at=time.monotonic())
            traffic.start_tcp.return_value = traffic.sessions["tcp-2"] = Mock(
                session_id="tcp-2", running=True, started_at=time.monotonic(), output_path=str(result))
            pool = Streams(traffic)
            request = dict(action="start", src=1, dst=13, rate=940, seconds=20)
            pool.handle(request)
            reply = pool.handle(dict(request, protocol="tcp"))
            self.assertEqual([r["protocol"] for r in reply["streams"]], ["udp", "tcp"])
            traffic.start_tcp.assert_called_once_with("h1", "h13", "940K", 20, 5306, dscp=0)
            pool.finish("tcp-2", "Finished")
            self.assertEqual(pool.history[0]["bps"], 900000)
            self.assertEqual(pool.history[0]["retransmits"], 2)
            with self.assertRaises(ValueError):
                validate(dict(request, protocol="icmp"))

    # Give independent flows distinct ports and enforce the nine-session limit for a shared
    # destination.
    def test_concurrent_shared_destination(self):
        traffic = Mock()
        traffic.sessions = {}
        def launch(src, dst, rate, duration, port, dscp=0):
            session = Mock(session_id=src, running=True, started_at=time.monotonic(),
                           output_path="missing.json")
            traffic.sessions[src] = session
            return session
        traffic.start_udp.side_effect = launch
        pool = Streams(traffic)
        request = dict(action="start", src=1, dst=13, rate=500, seconds=30)
        pool.handle(request)
        with self.assertRaises(ValueError):
            pool.handle(request)
        for src in range(2, 10):
            pool.handle(dict(request, src=src))
        self.assertEqual(len({r["port"] for r in pool.active.values()}), 9)
        with self.assertRaises(ValueError):
            pool.handle(dict(request, src=10))
        pool.handle(dict(action="stop", id="h1"))
        traffic.stop.assert_called_once_with("h1")
        self.assertEqual(len(pool.active), 8)
        pool.handle(dict(action="stop"))
        self.assertFalse(pool.active)

    # Verify the delay-minimum interactive path and the spare-bandwidth bulk path on the same
    # graph.
    def test_class_paths(self):
        from routing.classes import service_path
        graph = nx.DiGraph()
        for core, delay, capacity in ((1, 1, 10), (2, 4, 50)):
            graph.add_edges_from([(4, core), (core, 8)], delay_ms=delay, bandwidth_mbps=capacity)
        self.assertEqual(service_path(graph, 4, 8, 46).path, (4, 1, 8))
        self.assertEqual(service_path(graph, 4, 8, 8).path, (4, 2, 8))
        graph[4][2]["smoothed_utilization"] = 0.95
        self.assertEqual(service_path(graph, 4, 8, 8).path, (4, 1, 8))

