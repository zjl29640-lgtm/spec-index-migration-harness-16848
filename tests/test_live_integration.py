"""Live infrastructure checks against real PostgreSQL, Redis and HTTP.

These tests run when REQUIRE_LIVE_INFRA=1 or PGHOST is present, which
is exactly the docker compose verify service. They talk to the stack
directly with the native pg8000 and redis drivers plus urllib, so a
substitute implementation cannot satisfy them. Offline runs skip them.
"""

import json
import os
import time
import unittest
import urllib.request

LIVE = os.environ.get("REQUIRE_LIVE_INFRA") == "1" or bool(os.environ.get("PGHOST"))
API_BASE = os.environ.get("API_BASE_URL", "http://api:8080").rstrip("/")


def http_json(method, path, body=None):
    data = json.dumps(body).encode("utf-8") if body is not None else None
    request = urllib.request.Request(
        API_BASE + path, data=data, method=method,
        headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(request, timeout=10) as response:
        return response.status, json.loads(response.read().decode("utf-8"))


@unittest.skipUnless(LIVE, "live infrastructure not configured")
class LiveIntegrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import pg8000.dbapi
        import redis

        cls.pg8000 = pg8000
        cls.redis_module = redis
        cls.suffix = str(int(time.time() * 1000))[-8:]
        cls.doc_ids = ["livecheck-%s-a" % cls.suffix,
                       "livecheck-%s-b" % cls.suffix]
        cls.documents = [
            {"id": cls.doc_ids[0], "title": "Zephyr Wireless Earbuds",
             "body": "Earbuds with a charging case", "tags": ["earbuds"],
             "category": "audio", "locale": "en-GB", "popularity": 700,
             "updated_at": "2026-05-30T09:00:00Z", "deleted": False},
            {"id": cls.doc_ids[1], "title": "Granite Kitchen Kettle",
             "body": "Kettle for the kitchen counter", "tags": ["kettle"],
             "category": "kitchen", "locale": "en-GB", "popularity": 120,
             "updated_at": "2026-05-29T09:00:00Z", "deleted": False},
        ]

    def pg_connection(self):
        return self.pg8000.dbapi.connect(
            host=os.environ.get("PGHOST", "db"),
            port=int(os.environ.get("PGPORT", "5432")),
            user=os.environ.get("PGUSER", "search"),
            password=os.environ.get("PGPASSWORD", "search"),
            database=os.environ.get("PGDATABASE", "search"),
            timeout=5,
        )

    def redis_client(self):
        return self.redis_module.Redis(
            host=os.environ.get("REDIS_HOST", "cache"),
            port=int(os.environ.get("REDIS_PORT", "6379")),
            decode_responses=True, socket_connect_timeout=5,
            socket_timeout=5)

    def test_01_health_reports_live_dependencies(self):
        status, health = http_json("GET", "/health")
        self.assertEqual(status, 200)
        self.assertEqual(health["status"], "ok")
        self.assertEqual(health["database"]["status"], "ok")
        self.assertEqual(health["cache"]["status"], "ok")

    def test_02_migrate_persists_rows_and_cache_keys(self):
        status, built = http_json("POST", "/migrate", {
            "documents": self.documents,
            "config": {"shard_count": 4, "reference_time": "2026-06-01T00:00:00Z",
                       "stopwords": ["the", "a", "for", "with"]},
            "synonyms": [["earbuds", "earphones", "headphones"],
                         ["kettle", "teapot"]],
        })
        self.assertEqual(status, 200)
        self.assertEqual(built["version"], 2)
        self.assertEqual(built["manifest"]["indexed_count"], 2)
        self.assertEqual(built["database"]["backend"], "postgres")
        self.assertEqual(built["cache"]["backend"], "redis")

        connection = self.pg_connection()
        try:
            cursor = connection.cursor()
            try:
                cursor.execute(
                    "SELECT column_name FROM information_schema.columns"
                    " WHERE table_name = 'documents'")
                columns = {row[0] for row in cursor.fetchall()}
                self.assertTrue(
                    {"id", "title", "term_weights", "shard"} <= columns)
                cursor.execute(
                    "SELECT id, term_weights FROM documents"
                    " WHERE id IN (%s, %s) ORDER BY id", tuple(self.doc_ids))
                rows = cursor.fetchall()
                self.assertEqual(len(rows), 2)
                weights = rows[0][1]
                if isinstance(weights, str):
                    weights = json.loads(weights)
                self.assertIn("earbud", weights)
                self.assertIn("earphon", weights)
                cursor.execute("SELECT count(*) FROM index_runs")
                self.assertGreaterEqual(cursor.fetchone()[0], 1)
            finally:
                cursor.close()
        finally:
            connection.close()

        client = self.redis_client()
        try:
            self.assertTrue(client.ping())
            manifest_raw = client.get("search:index:manifest")
            self.assertIsNotNone(manifest_raw)
            manifest = json.loads(manifest_raw)
            self.assertEqual(manifest["indexed_count"], 2)
            self.assertGreater(client.ttl("search:index:manifest"), 0)
            members = client.smembers("search:index:document_ids")
            self.assertEqual(set(self.doc_ids), set(members))
            before = int(client.info("stats")["total_commands_processed"])
        finally:
            client.close()

        status, found = http_json(
            "GET", "/search?q=wireless+earbuds&limit=5")
        self.assertEqual(status, 200)
        self.assertTrue(found["results"])
        self.assertEqual(found["results"][0]["id"], self.doc_ids[0])

        client = self.redis_client()
        try:
            after = int(client.info("stats")["total_commands_processed"])
            self.assertGreater(after, before)
            self.assertIsNotNone(client.get("search:query:wireless earbuds"))
        finally:
            client.close()

    def test_03_validate_and_document_endpoints(self):
        status, report = http_json("POST", "/validate", {"queries": [
            {"query": "wireless earbuds", "legacy_top": [self.doc_ids[0]]},
            {"query": "kitchen kettle", "legacy_top": [self.doc_ids[1]]},
        ]})
        self.assertEqual(status, 200)
        self.assertEqual(report["query_count"], 2)
        self.assertEqual(report["mean_overlap_at_k"], 1.0)
        status, document = http_json("GET", "/documents/" + self.doc_ids[0])
        self.assertEqual(status, 200)
        self.assertEqual(document["document"]["id"], self.doc_ids[0])
        status, stats = http_json("GET", "/stats")
        self.assertEqual(status, 200)
        self.assertEqual(stats["database"]["backend"], "postgres")
        self.assertEqual(stats["cache"]["backend"], "redis")
        self.assertGreaterEqual(stats["database"]["documents"], 2)

    @classmethod
    def tearDownClass(cls):
        # Restore the seeded catalogue so later checks see seed data and
        # remove the probe rows and keys created by this class.
        try:
            import pathlib
            root = pathlib.Path(__file__).resolve().parents[1]
            seed = json.loads((root / "app/data/legacy_index.json").read_text())
            config = json.loads((root / "app/data/config.json").read_text())
            synonyms = json.loads((root / "app/data/synonyms.json").read_text())
            http_json("POST", "/migrate", {"documents": seed, "config": config,
                                           "synonyms": synonyms})
        except Exception:
            pass


if __name__ == "__main__":
    unittest.main()
