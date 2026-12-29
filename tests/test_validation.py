import unittest

from helpers import CONFIG, QUERIES, SEED, SYNONYMS, doc
from search_migration import build_index, validate_migration


class ValidationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.index = build_index(SEED, config=CONFIG, synonyms=SYNONYMS)

    def test_seed_queries_report(self):
        report = validate_migration(self.index, QUERIES, config=CONFIG, synonyms=SYNONYMS)
        self.assertEqual(report["query_count"], 6)
        self.assertGreater(report["mean_overlap_at_k"], 0.0)
        self.assertAlmostEqual(report["zero_result_rate"], round(1 / 6, 6))

    def test_thresholds_gate_passed_flag(self):
        strict = validate_migration(self.index, QUERIES, config=CONFIG,
                                    synonyms=SYNONYMS, min_overlap=0.99)
        self.assertFalse(strict["passed"])
        lenient = validate_migration(self.index, QUERIES, config=CONFIG,
                                     synonyms=SYNONYMS, min_overlap=0.0,
                                     max_zero_result_rate=0.5)
        self.assertTrue(lenient["passed"])

    def test_exact_overlap_is_one(self):
        rows = [doc("only-1", "Kettle", category="kitchen")]
        index = build_index(rows, config=CONFIG)
        report = validate_migration(
            index, [{"query": "kettle", "legacy_top": ["only-1"]}], config=CONFIG)
        self.assertEqual(report["mean_overlap_at_k"], 1.0)
        self.assertEqual(report["zero_result_rate"], 0.0)

    def test_empty_query_set(self):
        report = validate_migration(self.index, [], config=CONFIG)
        self.assertEqual(report["query_count"], 0)
        self.assertEqual(report["mean_overlap_at_k"], 0.0)
        self.assertEqual(report["zero_result_rate"], 0.0)

    def test_empty_legacy_list_excluded_from_overlap(self):
        queries = [{"query": "zqxw", "legacy_top": []}]
        report = validate_migration(self.index, queries, config=CONFIG)
        self.assertEqual(report["mean_overlap_at_k"], 0.0)
        self.assertEqual(report["zero_result_rate"], 1.0)


if __name__ == "__main__":
    unittest.main()
