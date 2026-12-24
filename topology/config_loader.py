"""Load project YAML configuration with useful error reporting."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml


class ConfigurationError(ValueError):
    """Raised when a project configuration cannot be used safely."""


# Read one project configuration as a mapping and report invalid syntax or structure near its
# source.
def load_yaml(path: str | Path) -> dict[str, Any]:
    config_path = Path(path).expanduser().resolve()
    try:
        with config_path.open("r", encoding="utf-8") as stream:
            value = yaml.safe_load(stream)
    except (OSError, yaml.YAMLError) as exc:
        raise ConfigurationError(f"cannot load {config_path}: {exc}") from exc
    if not isinstance(value, dict):
        raise ConfigurationError(f"{config_path} must contain a YAML mapping")
    return value


# Derive the chosen topological profile from the base YAML. The studio profile sets small
# reproducible link capacities and adds alternate paths for the experiments.
def campus_profile(path):
    import os
    topology = load_yaml(path)
    profile = os.getenv("CAMPUS_PROFILE")
    if profile == "studio":
        topology["name"] = "campus-studio"
        # Retire the library switch but preserve existing host addresses.
        topology["switches"] = [s for s in topology["switches"] if s["name"] != "s7"]
        segments = {s["name"]: s.get("segment") for s in topology["switches"]}
        moved = {"h10": "s4", "h11": "s5", "h12": "s6"}
        for host in topology["hosts"]:
            if host["name"] in moved:
                switch = moved[host["name"]]
                host.update(switch=switch, switch_port=7, segment=segments[switch])
        for link in topology["links"]:
            if link["a"] in moved:
                link.update(b=moved[link["a"]], b_port=7)
        topology["links"] = [l for l in topology["links"] if "s7" not in (l["a"], l["b"])]
        for link in topology["links"]:
            link["bandwidth_mbps"] = {"host": 10, "core": 5, "uplink": 2}[link["kind"]]
        for access, core, port in [(4,3,6), (5,3,7), (6,2,7), (8,1,7)]:
            topology["links"].append(dict(a=f"s{access}", b=f"s{core}", a_port=6,
                                          b_port=port, kind="uplink", bandwidth_mbps=1, delay_ms=5))
    if profile in ("lab5", "lab1"):
        for link in topology["links"]:
            if link["kind"] == "uplink":
                link["bandwidth_mbps"] = 5 if profile == "lab5" else 1
    return topology


# Load topology, routing and telemetry settings together so the controller uses the same
# parameters as the current campus profile.
def project_config(project_root: str | Path) -> dict[str, Any]:
    root = Path(project_root)
    return {
        "topology": campus_profile(root / "configs" / "campus_network.yaml"),
        "routing": load_yaml(root / "configs" / "routing.yaml"),
        "monitoring": load_yaml(root / "configs" / "monitoring.yaml"),
    }
