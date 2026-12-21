import os
import unittest
from unittest.mock import patch
import networkx as nx

from experiments.studio import validate
from routing.baseline import ManualPolicy
from topology.config_loader import campus_profile
from topology.topology_validator import validate_topology


class StudioTests(unittest.TestCase):
    @patch.dict(os.environ, CAMPUS_PROFILE="studio")
    def test_expanded_campus(self):
        config = campus_profile("configs/campus_network.yaml")
        self.assertEqual(validate_topology(config, require_campus=True)["links"], 33)

    def test_manual_fallback(self):
        graph = nx.DiGraph([(4, 1), (1, 8), (4, 3), (3, 8)])
        policy = ManualPolicy(3)
        self.assertEqual(policy.calculate(graph, 4, 8).path, (4, 3, 8))
        graph.remove_edge(3, 8)
        self.assertEqual(policy.calculate(graph, 4, 8).path, (4, 1, 8))

    def test_controls(self):
        data = dict(action="start", src=1, dst=13, rate=940, seconds=20)
        self.assertEqual(validate(data), data)
        for invalid in [dict(src=13), dict(dst=16), dict(rate=5001), dict(seconds=-1), dict(action="other")]:
            with self.assertRaises(ValueError):
                validate(data | invalid)

