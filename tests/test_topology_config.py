from __future__ import annotations

import copy
import unittest
from pathlib import Path

from topology.config_loader import ConfigurationError, load_yaml
from topology.topology_validator import validate_topology

ROOT = Path(__file__).resolve().parents[1]


# Reject duplicate addresses, duplicate port assignments, unknown endpoints and graphs without
# valid end-to-end reachability.
class TopologyValidationTests(unittest.TestCase):
    # Reload a clean topology for each test so intentionally invalid edits do not leak into later
    # cases.
    def setUp(self) -> None:
        self.config = load_yaml(ROOT / "configs" / "campus_network.yaml")

    def test_campus_inventory(self) -> None:
        self.assertEqual(
            validate_topology(self.config, require_campus=True),
            {"hosts": 15, "switches": 8, "links": 28, "inter_switch_links": 13},
        )

    def test_duplicate_ip_rejected(self) -> None:
        invalid = copy.deepcopy(self.config)
        invalid["hosts"][1]["ip"] = invalid["hosts"][0]["ip"]
        with self.assertRaisesRegex(ConfigurationError, "duplicate IP"):
            validate_topology(invalid)

    def test_duplicate_port_rejected(self) -> None:
        invalid = copy.deepcopy(self.config)
        invalid["links"][1]["a_port"] = invalid["links"][0]["a_port"]
        with self.assertRaisesRegex(ConfigurationError, "duplicate port"):
            validate_topology(invalid)

    def test_invalid_endpoint_rejected(self) -> None:
        invalid = copy.deepcopy(self.config)
        invalid["links"][0]["b"] = "s99"
        with self.assertRaisesRegex(ConfigurationError, "invalid endpoints"):
            validate_topology(invalid)

    def test_disconnected_topology_rejected(self) -> None:
        invalid = copy.deepcopy(self.config)
        invalid["links"] = [link for link in invalid["links"] if "h15" not in (link["a"], link["b"])]
        with self.assertRaisesRegex(ConfigurationError, "disconnected"):
            validate_topology(invalid)


if __name__ == "__main__":
    unittest.main()
