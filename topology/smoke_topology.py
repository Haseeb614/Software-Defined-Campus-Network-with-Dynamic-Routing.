"""Minimal two-host, one-switch topology for Phase 1 validation."""

from mininet.topo import Topo


class SmokeTopology(Topo):
    def build(self):
        switch = self.addSwitch("s1", protocols="OpenFlow13")
        for host_name in ("h1", "h2"):
            host = self.addHost(host_name)
            self.addLink(host, switch)


topos = {"smoke": SmokeTopology}

