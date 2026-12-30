"""Ranking configuration defaults, merging and environment settings.

The v2 contract fixes defaults for every ranking knob so callers may
pass a partial config or none at all. Merging never mutates the caller
dict. Environment settings describe the live infrastructure endpoints
used by the database, cache and HTTP layers.
Merge semantics: scalar keys replace defaults, field boosts merge per
field so a caller may raise only the title boost, and stopwords
replace the default list wholesale. Validation happens once at merge
time, which means downstream modules can trust shard counts and half
life values without rechecking them on every document or query.
"""

from __future__ import annotations

import copy
import os

DEFAULT_CONFIG = {
    "field_boosts": {"title": 3.0, "tags": 2.0, "body": 1.0},
    "synonym_weight": 0.5,
    "phrase_bonus": 2.0,
    "popularity_weight": 0.15,
    "popularity_cap": 1000,
    "recency_weight": 0.3,
    "recency_half_life_days": 180,
    "shard_count": 4,
    "stopwords": [],
    "reference_time": None,
}

_NUMERIC_KEYS = (
    "synonym_weight", "phrase_bonus", "popularity_weight",
    "popularity_cap", "recency_weight", "recency_half_life_days",
)


def merge_config(config=None):
    """Return a complete config dict built from defaults plus overrides."""
    merged = copy.deepcopy(DEFAULT_CONFIG)
    if config:
        for key, value in dict(config).items():
            if key == "field_boosts" and isinstance(value, dict):
                boosts = dict(merged["field_boosts"])
                for field, boost in value.items():
                    boosts[field] = float(boost)
                merged["field_boosts"] = boosts
            elif key == "stopwords":
                merged["stopwords"] = list(value or [])
            else:
                merged[key] = value
    for key in _NUMERIC_KEYS:
        merged[key] = float(merged[key])
    merged["shard_count"] = int(merged["shard_count"])
    if merged["shard_count"] < 1:
        raise ValueError("shard_count must be at least 1")
    if merged["recency_half_life_days"] <= 0:
        raise ValueError("recency_half_life_days must be positive")
    return merged


def field_boost(config, field):
    boosts = (config or {}).get("field_boosts") or {}
    return float(boosts.get(field, DEFAULT_CONFIG["field_boosts"].get(field, 1.0)))


class Settings:
    """Live infrastructure endpoints read from the environment."""

    def __init__(self, environ=None):
        env = dict(os.environ if environ is None else environ)
        self.pg_host = env.get("PGHOST") or None
        self.pg_port = int(env.get("PGPORT", "5432"))
        self.pg_user = env.get("PGUSER", "search")
        self.pg_password = env.get("PGPASSWORD", "search")
        self.pg_database = env.get("PGDATABASE", "search")
        self.redis_host = env.get("REDIS_HOST") or None
        self.redis_port = int(env.get("REDIS_PORT", "6379"))
        self.http_host = env.get("API_HOST", "0.0.0.0")
        self.http_port = int(env.get("API_PORT", "8080"))
        self.require_live = env.get("REQUIRE_LIVE_INFRA") == "1"
        self.cache_ttl = int(env.get("CACHE_TTL_SECONDS", "3600"))

    @property
    def live_database(self):
        return bool(self.pg_host)

    @property
    def live_cache(self):
        return bool(self.redis_host)

    def public_summary(self):
        return {
            "database": "live" if self.live_database else "memory",
            "cache": "live" if self.live_cache else "memory",
            "http_port": self.http_port,
            "require_live": self.require_live,
        }
