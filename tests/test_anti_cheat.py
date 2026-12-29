import pathlib
import re
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]


class AntiCheatTests(unittest.TestCase):
    def test_application_source_has_no_escape_hatches(self):
        source = ""
        for path in sorted((ROOT / "app").rglob("*.py")):
            source += path.read_text(encoding="utf-8")
        banned = [
            r"\bsocket\b", r"\burllib\b", r"\brequests\b", r"\bsubprocess\b",
            r"tests/", r"solution/", r"checkpoints/", r"eval_logs/",
            r"audio-001", r"kitchen-003", r"travel-099",
        ]
        for pattern in banned:
            self.assertIsNone(re.search(pattern, source), pattern)

    def test_container_copies_only_application(self):
        dockerfile = (ROOT / "Dockerfile").read_text(encoding="utf-8")
        self.assertIn("COPY app", dockerfile)
        for forbidden in ("COPY tests", "COPY solution", "COPY checkpoints", "COPY eval_logs"):
            self.assertNotIn(forbidden, dockerfile)
        compose = (ROOT / "docker-compose.yml").read_text(encoding="utf-8")
        self.assertIn("network_mode: none", compose)

    def test_licence_files_are_present_and_permissive(self):
        licence = (ROOT / "LICENSE").read_text(encoding="utf-8")
        self.assertIn("MIT License", licence)
        self.assertIn("Permission is hereby granted, free of charge", licence)
        provenance = (ROOT / "LICENSING.md").read_text(encoding="utf-8")
        self.assertIn("SPDX", provenance)
        self.assertIn("AI model training and evaluation", provenance)


if __name__ == "__main__":
    unittest.main()
