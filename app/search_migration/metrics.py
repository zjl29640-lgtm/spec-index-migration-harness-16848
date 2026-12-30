"""In process counters and latency samples for the index service.

The registry is deliberately small: named integer counters, a bounded
list of latency samples per operation and a snapshot method that the
stats endpoint and the offline pipeline both consume. A lock guards the
structures because the HTTP server is threaded.
Sampling policy: latency buckets keep the most recent samples only, so
the mean and maximum describe current behaviour rather than the whole
process lifetime. Counters are monotonic between resets and are safe
to increment from HTTP handler threads. The snapshot is JSON ready and
is embedded directly into the stats response without further shaping.
"""

from __future__ import annotations

import threading
import time


class MetricsRegistry:
    def __init__(self, sample_limit=200):
        self._lock = threading.Lock()
        self._counters = {}
        self._samples = {}
        self._sample_limit = int(sample_limit)
        self._started_at = time.time()

    def increment(self, name, amount=1):
        with self._lock:
            self._counters[name] = self._counters.get(name, 0) + int(amount)
            return self._counters[name]

    def counter(self, name):
        with self._lock:
            return self._counters.get(name, 0)

    def observe(self, name, seconds):
        with self._lock:
            bucket = self._samples.setdefault(name, [])
            bucket.append(float(seconds))
            if len(bucket) > self._sample_limit:
                del bucket[: len(bucket) - self._sample_limit]
            return len(bucket)

    def timed(self, name):
        return _Timer(self, name)

    def snapshot(self):
        with self._lock:
            counters = dict(sorted(self._counters.items()))
            samples = {name: list(values)
                       for name, values in sorted(self._samples.items())}
        latency = {}
        for name, values in samples.items():
            if values:
                latency[name] = {
                    "count": len(values),
                    "mean_ms": round(1000.0 * sum(values) / len(values), 3),
                    "max_ms": round(1000.0 * max(values), 3),
                    "p95_ms": round(1000.0 * percentile(values, 0.95), 3),
                }
        return {
            "uptime_seconds": round(time.time() - self._started_at, 3),
            "counters": counters,
            "latency": latency,
        }

    def reset(self):
        with self._lock:
            self._counters.clear()
            self._samples.clear()
            self._started_at = time.time()


class _Timer:
    def __init__(self, registry, name):
        self._registry = registry
        self._name = name
        self._start = None

    def __enter__(self):
        self._start = time.perf_counter()
        return self

    def __exit__(self, exc_type, exc, tb):
        if self._start is not None:
            self._registry.observe(self._name, time.perf_counter() - self._start)
        return False


def percentile(values, fraction):
    """Nearest rank percentile of a sample list, or None when empty."""
    if not values:
        return None
    ordered = sorted(values)
    rank = int(round(fraction * (len(ordered) - 1)))
    rank = max(0, min(len(ordered) - 1, rank))
    return ordered[rank]
