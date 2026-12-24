"""Bounded JSON event log and atomic dashboard-state publication."""

from __future__ import annotations

import json
import os
import threading
from collections import deque
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


# The event log records discrete decisions. The published snapshot represents current controller
# state for the browser.
class EventStore:
    def __init__(self, event_path: str | Path, state_path: str | Path, *, history_size: int = 1000, max_bytes: int = 5_000_000) -> None:
        self.event_path = Path(event_path)
        self.state_path = Path(state_path)
        self.max_bytes = max_bytes
        self.history: deque[dict[str, Any]] = deque(maxlen=history_size)
        self._lock = threading.RLock()
        self.event_path.parent.mkdir(parents=True, exist_ok=True)
        self.state_path.parent.mkdir(parents=True, exist_ok=True)

    # Record the timestamp and context of a controller event so an experiment can trace what led
    # to a route change.
    def emit(self, event_type: str, **fields: Any) -> dict[str, Any]:
        event = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "event_type": event_type,
            **fields,
        }
        line = json.dumps(event, sort_keys=True, default=str) + "\n"
        with self._lock:
            self.history.append(event)
            if self.event_path.exists() and self.event_path.stat().st_size + len(line) > self.max_bytes:
                rotated = self.event_path.with_suffix(self.event_path.suffix + ".1")
                if rotated.exists():
                    rotated.unlink()
                self.event_path.replace(rotated)
            with self.event_path.open("a", encoding="utf-8") as stream:
                stream.write(line)
        return event

    # Publish a complete JSON snapshot atomically so the dashboard cannot read a partially written
    # state document.
    def publish(self, state: dict[str, Any]) -> None:
        payload = {"published_at": datetime.now(timezone.utc).isoformat(), **state}
        temporary = self.state_path.with_suffix(self.state_path.suffix + ".tmp")
        with self._lock:
            temporary.write_text(json.dumps(payload, indent=2, default=str) + "\n", encoding="utf-8")
            os.replace(temporary, self.state_path)
