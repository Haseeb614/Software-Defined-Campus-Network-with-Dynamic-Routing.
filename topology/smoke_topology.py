"""Minimal two-host, one-switch topology for Phase 1 validation."""

from mininet.topo import Topo


# A small two-host topology verifies basic controller and switch connectivity before a full campus
# run.
class SmokeTopology(Topo):
    # Create a minimal path so smoke-test failures are easier to diagnose than failures in the
    # full mesh.
    def build(self):
        switch = self.addSwitch("s1", protocols="OpenFlow13")
        for host_name in ("h1", "h2"):
            host = self.addHost(host_name)
            self.addLink(host, switch)


topos = {"smoke": SmokeTopology}

