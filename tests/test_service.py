import contextlib
import http.client
import importlib.util
import io
import pathlib
import json
import os
import threading
import unittest

from helpers import CONFIG, QUERIES, SEED, SYNONYMS
from search_migration import IndexService, run_pipeline


class ServicePipelineTests(unittest.TestCase):
    def test_run_pipeline_exercises_every_layer(self):
        summary = run_pipeline(SEED, CONFIG, SYNONYMS, QUERIES)
        self.assertEqual(summary["version"], "3.0.0")
        self.assertEqual(summary["manifest"]["indexed_count"], 61)
        self.assertEqual(summary["health"], "ok")
        self.assertEqual(summary["database"]["backend"],
                         "postgres" if os.environ.get("PGHOST") else "memory")
        self.assertTrue(summary["results"])
        self.assertTrue(summary["results"][0]["id"].startswith("audio"))
        self.assertIn("audio-001", [item["id"] for item in summary["results"]])
        self.assertTrue(summary["validation"]["passed"])

    def test_http_server_endpoints_over_tcp(self):
        service = IndexService(config=CONFIG, synonym_groups=SYNONYMS)
        service.build(SEED)
        server = service.create_http_server(host="127.0.0.1", port=0)
        port = server.server_address[1]
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            def call(method, path, body=None):
                connection = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
                try:
                    payload = json.dumps(body) if body is not None else None
                    headers = {"Content-Type": "application/json"} if body else {}
                    connection.request(method, path, body=payload, headers=headers)
                    response = connection.getresponse()
                    return response.status, json.loads(response.read())
                finally:
                    connection.close()

            status, health = call("GET", "/health")
            self.assertEqual(status, 200)
            self.assertEqual(health["status"], "ok")
            status, found = call("GET", "/search?q=wireless+earbuds&limit=3")
            self.assertEqual(status, 200)
            self.assertTrue(found["results"][0]["id"].startswith("audio"))
            status, document = call("GET", "/documents/audio-001")
            self.assertEqual(status, 200)
            self.assertEqual(document["document"]["id"], "audio-001")
            status, report = call("POST", "/validate", {"queries": QUERIES})
            self.assertEqual(status, 200)
            self.assertEqual(report["query_count"], 6)
            status, stats = call("GET", "/stats")
            self.assertEqual(status, 200)
            self.assertEqual(stats["manifest"]["indexed_count"], 61)
            status, missing = call("GET", "/nope")
            self.assertEqual(status, 404)
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=5)


if __name__ == "__main__":
    unittest.main()


class EntrypointTests(unittest.TestCase):
    def test_main_module_run_all(self):
        root = pathlib.Path(__file__).resolve().parents[1]
        spec = importlib.util.spec_from_file_location(
            "app_main", root / "app" / "main.py")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        summary = module.run_all()
        self.assertEqual(summary["manifest"]["indexed_count"], 61)
        self.assertGreaterEqual(len(summary["modules"]), 14)

    def test_package_main_check_mode(self):
        from search_migration import __main__ as package_main
        buffer = io.StringIO()
        with contextlib.redirect_stdout(buffer):
            code = package_main.main(["check"])
        self.assertEqual(code, 0)
        payload = json.loads(buffer.getvalue())
        self.assertEqual(payload["indexed"], 61)
        self.assertEqual(payload["health"], "ok")
