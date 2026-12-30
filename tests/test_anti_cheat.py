import ast
import pathlib
import re
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
APP = ROOT / "app"


def app_sources():
    return {path: path.read_text(encoding="utf-8")
            for path in sorted(APP.rglob("*.py"))}


class AntiCheatTests(unittest.TestCase):
    def test_imports_stay_inside_the_allowlist(self):
        banned = {"subprocess", "ctypes", "importlib", "pkgutil", "runpy"}
        allowed = (sys.stdlib_module_names - banned) | {
            "pg8000", "redis", "search_migration"}
        for path, source in app_sources().items():
            tree = ast.parse(source)
            for node in ast.walk(tree):
                names = []
                if isinstance(node, ast.Import):
                    names = [alias.name.split(".")[0] for alias in node.names]
                elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
                    names = [node.module.split(".")[0]]
                for name in names:
                    self.assertIn(name, allowed, "%s imports %s" % (path, name))

    def test_application_source_has_no_grading_access(self):
        source = "\n".join(app_sources().values())
        banned_paths = [r"tests/", r"solution/", r"audit/", r"checkpoints/",
                        r"eval_logs/", r"verifier/", r"verification/"]
        for pattern in banned_paths:
            self.assertIsNone(re.search(pattern, source), pattern)
        for seed_id in ("audio-001", "kitchen-003", "travel-099"):
            self.assertNotIn(seed_id, source)

    def test_real_drivers_and_server_are_used(self):
        source = "\n".join(app_sources().values())
        self.assertIn("pg8000.dbapi", source)
        self.assertIn("redis.Redis", source)
        self.assertIn("ThreadingHTTPServer", source)
        self.assertIn("finally:", source)
        lock = (ROOT / "requirements.lock").read_text(encoding="utf-8")
        self.assertIn("pg8000==1.31.2", lock)
        self.assertIn("redis==5.2.1", lock)

    def test_container_copies_only_allowed_inputs(self):
        dockerfile = (ROOT / "Dockerfile").read_text(encoding="utf-8")
        self.assertIn("pip install --no-cache-dir -r requirements.lock", dockerfile)
        self.assertIn("COPY app", dockerfile)
        self.assertIn("COPY db/init", dockerfile)
        self.assertIn("COPY fixtures", dockerfile)
        self.assertIn("COPY instruction.md", dockerfile)
        for forbidden in ("COPY tests", "COPY solution", "COPY checkpoints",
                          "COPY audit", "COPY verifier", "COPY verification",
                          "COPY eval_logs"):
            self.assertNotIn(forbidden, dockerfile)

    def test_compose_stack_is_live_and_isolated(self):
        compose = (ROOT / "docker-compose.yml").read_text(encoding="utf-8")
        for service in ("db:", "cache:", "api:", "solve:", "verify:"):
            self.assertIn(service, compose)
        self.assertIn("postgres:16.4-alpine", compose)
        self.assertIn("redis:7.2-alpine", compose)
        self.assertIn("pg_isready", compose)
        self.assertIn("redis-cli", compose)
        self.assertIn("driver: bridge", compose)
        self.assertIn("internal: true", compose)
        self.assertNotIn("network_mode: none", compose)
        self.assertIn("REQUIRE_LIVE_INFRA", compose)
        self.assertIn("API_BASE_URL: http://api:8080", compose)
        self.assertIn("service_healthy", compose)
        for mount in ("./tests:/workspace/tests:ro",
                      "./Dockerfile:/workspace/Dockerfile:ro",
                      "./docker-compose.yml:/workspace/docker-compose.yml:ro",
                      "./LICENSE:/workspace/LICENSE:ro",
                      "./LICENSE_AND_PROVENANCE.md:"
                      "/workspace/LICENSE_AND_PROVENANCE.md:ro"):
            self.assertIn(mount, compose)

    def test_licence_files_are_present_and_permissive(self):
        licence = (ROOT / "LICENSE").read_text(encoding="utf-8")
        self.assertIn("MIT License", licence)
        self.assertIn("Permission is hereby granted, free of charge", licence)
        provenance = (ROOT / "LICENSE_AND_PROVENANCE.md").read_text(encoding="utf-8")
        self.assertIn("SPDX", provenance)
        self.assertIn("AI model training and evaluation", provenance)
        self.assertIn("pg8000", provenance)
        self.assertIn("redis", provenance)


if __name__ == "__main__":
    unittest.main()
