"""Bounded structured audit trail for service operations.

Events are kept in a ring buffer with monotonic sequence numbers. The
service records builds, searches, persistence and cache activity so the
stats endpoint can show recent activity and tests can assert that an
operation was recorded exactly once.
Operational notes: sequence numbers never reuse a value within one
process, so consumers can detect gaps after ring buffer eviction. The
summary view groups by event name for the stats endpoint, while the
recent view preserves insertion order for debugging a single request.
Timestamps use wall clock seconds because audit entries are compared
with database run rows and cache publication times by operators.
"""

from __future__ import annotations

import threading
import time


class AuditLog:
    def __init__(self, capacity=500):
        self._lock = threading.Lock()
        self._capacity = int(capacity)
        self._events = []
        self._sequence = 0

    def record(self, event, **fields):
        with self._lock:
            self._sequence += 1
            entry = {
                "sequence": self._sequence,
                "event": str(event),
                "at": round(time.time(), 3),
            }
            for key in sorted(fields):
                entry[key] = fields[key]
            self._events.append(entry)
            if len(self._events) > self._capacity:
                del self._events[: len(self._events) - self._capacity]
            return dict(entry)

    def recent(self, limit=20):
        with self._lock:
            return [dict(entry) for entry in self._events[-int(limit):]]

    def count(self, event=None):
        with self._lock:
            if event is None:
                return len(self._events)
            return sum(1 for entry in self._events if entry["event"] == event)

    def summary(self):
        with self._lock:
            totals = {}
            for entry in self._events:
                totals[entry["event"]] = totals.get(entry["event"], 0) + 1
            return {"total": len(self._events), "by_event": dict(sorted(totals.items()))}


def filter_events(events, event):
    """Return only the audit entries matching one event name."""
    return [entry for entry in events if entry.get("event") == event]
