"""Load project YAML configuration with useful error reporting."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml


class ConfigurationError(ValueError):
    """Raised when a project configuration cannot be used safely."""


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


def project_config(project_root: str | Path) -> dict[str, Any]:
    root = Path(project_root)
    return {
        "topology": load_yaml(root / "configs" / "campus_network.yaml"),
        "routing": load_yaml(root / "configs" / "routing.yaml"),
        "monitoring": load_yaml(root / "configs" / "monitoring.yaml"),
    }
