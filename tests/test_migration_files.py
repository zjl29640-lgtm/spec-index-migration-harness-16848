import json
import pathlib
import tempfile
import unittest

from helpers import CONFIG, SEED, SYNONYMS
from search_migration import build_index, migrate_file, rollback


class MigrationFileTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = pathlib.Path(self.tmp.name)
        self.input = self.dir / "legacy.json"
        self.output = self.dir / "index_v2.json"
        self.checkpoint = self.dir / "checkpoint.json"
        self.input.write_text(json.dumps(SEED), encoding="utf-8")

    def tearDown(self):
        self.tmp.cleanup()

    def run_migration(self, **kwargs):
        return migrate_file(self.input, self.output, self.checkpoint,
                            config=CONFIG, synonyms=SYNONYMS, **kwargs)

    def test_full_migration_matches_direct_build(self):
        manifest = self.run_migration(batch_size=10)
        direct = build_index(SEED, config=CONFIG, synonyms=SYNONYMS)
        self.assertEqual(manifest["checksum"], direct["manifest"]["checksum"])
        saved = json.loads(self.output.read_text(encoding="utf-8"))
        self.assertEqual(saved["version"], 2)
        state = json.loads(self.checkpoint.read_text(encoding="utf-8"))
        self.assertTrue(state["complete"])
        self.assertEqual(state["processed"], len(SEED))
        self.assertFalse(pathlib.Path(str(self.output) + ".tmp").exists())

    def test_interrupt_then_resume_equals_uninterrupted(self):
        with self.assertRaises(RuntimeError):
            self.run_migration(batch_size=10, fail_after_batches=2)
        self.assertFalse(self.output.exists())
        state = json.loads(self.checkpoint.read_text(encoding="utf-8"))
        self.assertEqual(state["processed"], 20)
        self.assertFalse(state["complete"])
        manifest = self.run_migration(batch_size=7)
        direct = build_index(SEED, config=CONFIG, synonyms=SYNONYMS)
        self.assertEqual(manifest["checksum"], direct["manifest"]["checksum"])

    def test_resume_continues_from_checkpoint_not_restart(self):
        with self.assertRaises(RuntimeError):
            self.run_migration(batch_size=10, fail_after_batches=2)
        with self.assertRaises(RuntimeError):
            self.run_migration(batch_size=7, fail_after_batches=1)
        state = json.loads(self.checkpoint.read_text(encoding="utf-8"))
        self.assertEqual(state["processed"], 27)

    def test_rerun_is_idempotent_and_keeps_backup(self):
        first = self.run_migration(batch_size=25)
        second = self.run_migration(batch_size=25)
        self.assertEqual(first["checksum"], second["checksum"])
        self.assertTrue(pathlib.Path(str(self.output) + ".bak").exists())

    def test_rollback_restores_previous_output(self):
        self.output.write_text('{"version": 1}', encoding="utf-8")
        self.run_migration(batch_size=25)
        self.assertTrue(rollback(self.output))
        self.assertEqual(json.loads(self.output.read_text(encoding="utf-8")), {"version": 1})
        self.assertFalse(rollback(self.dir / "missing.json"))

    def test_bad_inputs_raise(self):
        self.input.write_text('{"not": "a list"}', encoding="utf-8")
        with self.assertRaises(ValueError):
            self.run_migration()
        self.input.write_text(json.dumps(SEED), encoding="utf-8")
        with self.assertRaises(ValueError):
            self.run_migration(batch_size=0)


if __name__ == "__main__":
    unittest.main()
