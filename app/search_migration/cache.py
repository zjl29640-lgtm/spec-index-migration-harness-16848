"""Redis cache through the real redis-py client over TCP.

When REDIS_HOST is present every operation builds a redis.Redis client
and issues real ping, setex, get, delete and sadd commands, closing the
client in a finally block. Without REDIS_HOST an in memory store with
the same interface and expiry semantics serves local unit runs. Writes
are guarded by a read first so an unchanged manifest is never rewritten.
Key layout: the manifest lives under one well known key, document ids
form a set under a second key, and each recorded query gets its own
prefixed key. All three carry the configured TTL so a stale index
expires on its own. Publication compares the stored manifest payload
before writing, which keeps repeated builds of identical input from
issuing redundant Redis commands or resetting the expiry clock.
"""

from __future__ import annotations

import json
import time

try:
    import redis
except ImportError:  # driver installed from requirements.lock in images
    redis = None

from .config import Settings
from .errors import DependencyError

MANIFEST_KEY = "search:index:manifest"
DOCUMENT_IDS_KEY = "search:index:document_ids"
QUERY_PREFIX = "search:query:"


class IndexCache:
    def __init__(self, settings=None):
        self.settings = settings or Settings()
        self._memory = {}
        self._memory_sets = {}

    @property
    def live(self):
        return bool(self.settings.redis_host)

    def _client(self):
        if redis is None:
            raise DependencyError("redis driver is not installed")
        return redis.Redis(
            host=self.settings.redis_host,
            port=self.settings.redis_port,
            decode_responses=True,
            socket_connect_timeout=5,
            socket_timeout=5,
        )

    def ping(self):
        if not self.live:
            return {"status": "memory", "keys": len(self._memory)}
        client = self._client()
        try:
            return {"status": "ok" if client.ping() else "error"}
        finally:
            client.close()

    def _memory_get(self, key):
        entry = self._memory.get(key)
        if entry is None:
            return None
        value, expires_at = entry
        if expires_at is not None and expires_at < time.time():
            del self._memory[key]
            return None
        return value

    def publish_index(self, index):
        manifest = index.get("manifest", {})
        payload = json.dumps(manifest, sort_keys=True)
        document_ids = sorted(index.get("documents", {}))
        ttl = int(self.settings.cache_ttl)
        if not self.live:
            if self._memory_get(MANIFEST_KEY) == payload:
                return {"written": False, "backend": "memory"}
            self._memory[MANIFEST_KEY] = (payload, time.time() + ttl)
            self._memory_sets[DOCUMENT_IDS_KEY] = set(document_ids)
            return {"written": True, "backend": "memory"}
        client = self._client()
        try:
            if client.get(MANIFEST_KEY) == payload:
                return {"written": False, "backend": "redis"}
            client.setex(MANIFEST_KEY, ttl, payload)
            client.delete(DOCUMENT_IDS_KEY)
            if document_ids:
                client.sadd(DOCUMENT_IDS_KEY, *document_ids)
                client.expire(DOCUMENT_IDS_KEY, ttl)
            return {"written": True, "backend": "redis"}
        finally:
            client.close()

    def cached_manifest(self):
        if not self.live:
            raw = self._memory_get(MANIFEST_KEY)
            return json.loads(raw) if raw else None
        client = self._client()
        try:
            raw = client.get(MANIFEST_KEY)
            return json.loads(raw) if raw else None
        finally:
            client.close()

    def record_query(self, query, results):
        key = QUERY_PREFIX + str(query).strip().lower()
        payload = json.dumps(results, sort_keys=True)
        ttl = int(self.settings.cache_ttl)
        if not self.live:
            self._memory[key] = (payload, time.time() + ttl)
            return {"key": key, "backend": "memory"}
        client = self._client()
        try:
            client.setex(key, ttl, payload)
            return {"key": key, "backend": "redis"}
        finally:
            client.close()

    def invalidate(self):
        if not self.live:
            self._memory.pop(MANIFEST_KEY, None)
            self._memory_sets.pop(DOCUMENT_IDS_KEY, None)
            return {"deleted": True, "backend": "memory"}
        client = self._client()
        try:
            client.delete(MANIFEST_KEY, DOCUMENT_IDS_KEY)
            return {"deleted": True, "backend": "redis"}
        finally:
            client.close()

    def key_summary(self):
        """Describe the well known cache keys and their remaining TTL."""
        keys = [MANIFEST_KEY, DOCUMENT_IDS_KEY]
        if not self.live:
            return {key: ("present" if self._memory_get(key) is not None
                          or key in self._memory_sets else "absent")
                    for key in keys}
        client = self._client()
        try:
            return {key: int(client.ttl(key)) for key in keys}
        finally:
            client.close()

    def stats(self):
        if not self.live:
            return {"backend": "memory", "keys": len(self._memory),
                    "document_ids": len(self._memory_sets.get(DOCUMENT_IDS_KEY, set()))}
        client = self._client()
        try:
            info = client.info("stats")
            return {
                "backend": "redis",
                "total_commands_processed": int(info.get("total_commands_processed", 0)),
                "manifest_ttl": int(client.ttl(MANIFEST_KEY)),
                "document_ids": int(client.scard(DOCUMENT_IDS_KEY)),
            }
        finally:
            client.close()
