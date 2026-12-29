import unittest

from helpers import CONFIG, SEED, SYNONYMS, doc
from search_migration import build_index, search


def ids(results):
    return [item["id"] for item in results]


class RankingTests(unittest.TestCase):
    def test_title_match_beats_body_match(self):
        rows = [
            doc("body-1", "Plain box", body="earbuds inside the box"),
            doc("title-1", "Earbuds", body="plain box"),
        ]
        index = build_index(rows, config=CONFIG)
        self.assertEqual(ids(search(index, "earbuds", config=CONFIG))[0], "title-1")

    def test_synonym_query_finds_indexed_term(self):
        rows = [doc("a-1", "Wireless earphones"), doc("a-2", "Wooden spoon", category="kitchen")]
        index = build_index(rows, config=CONFIG, synonyms=SYNONYMS)
        self.assertEqual(ids(search(index, "earbuds", config=CONFIG, synonyms=SYNONYMS)), ["a-1"])

    def test_phrase_bonus_lifts_exact_title(self):
        rows = [
            doc("scattered-1", "Wireless case for earbuds", popularity=500),
            doc("phrase-1", "Wireless earbuds", popularity=0),
        ]
        index = build_index(rows, config=CONFIG)
        self.assertEqual(ids(search(index, "wireless earbuds", config=CONFIG))[0], "phrase-1")

    def test_popularity_and_recency_signals(self):
        rows = [
            doc("old-1", "Kettle", category="kitchen", popularity=0,
                updated_at="2024-01-01T09:00:00Z"),
            doc("new-1", "Kettle", category="kitchen", popularity=800,
                updated_at="2026-05-30T09:00:00Z"),
        ]
        index = build_index(rows, config=CONFIG)
        self.assertEqual(ids(search(index, "kettle", config=CONFIG))[0], "new-1")

    def test_popularity_cap_limits_signal(self):
        rows = [
            doc("cap-1", "Kettle", category="kitchen", popularity=1000),
            doc("cap-2", "Kettle", category="kitchen", popularity=100000),
        ]
        index = build_index(rows, config=CONFIG)
        results = search(index, "kettle", config=CONFIG)
        self.assertEqual(results[0]["score"], results[1]["score"])

    def test_category_and_locale_filters(self):
        index = build_index(SEED, config=CONFIG, synonyms=SYNONYMS)
        kitchen = search(index, "kettle", config=CONFIG, synonyms=SYNONYMS, category="kitchen")
        self.assertTrue(kitchen)
        self.assertTrue(all(item["id"].startswith("kitchen") for item in kitchen))
        french = search(index, "cafe mug", config=CONFIG, locale="fr-FR")
        self.assertEqual(ids(french), ["travel-099"])
        self.assertEqual(search(index, "kettle", config=CONFIG, category="audio"), [])

    def test_pagination_is_stable_and_disjoint(self):
        index = build_index(SEED, config=CONFIG, synonyms=SYNONYMS)
        first = search(index, "travel", config=CONFIG, limit=3)
        second = search(index, "travel", config=CONFIG, limit=3, offset=3)
        self.assertEqual(len(first), 3)
        self.assertFalse(set(ids(first)) & set(ids(second)))
        self.assertEqual(first, search(index, "travel", config=CONFIG, limit=3))

    def test_ties_break_by_popularity_then_id(self):
        rows = [doc("b-2", "Kettle", category="kitchen"), doc("a-1", "Kettle", category="kitchen")]
        index = build_index(rows, config=CONFIG)
        self.assertEqual(ids(search(index, "kettle", config=CONFIG)), ["a-1", "b-2"])

    def test_empty_and_stopword_queries_return_nothing(self):
        index = build_index(SEED, config=CONFIG)
        self.assertEqual(search(index, "", config=CONFIG), [])
        self.assertEqual(search(index, "the and for", config=CONFIG), [])
        self.assertEqual(search(index, "zqxw nonexistent", config=CONFIG), [])

    def test_invalid_pagination_raises(self):
        index = build_index(SEED, config=CONFIG)
        with self.assertRaises(ValueError):
            search(index, "kettle", config=CONFIG, offset=-1)
        with self.assertRaises(ValueError):
            search(index, "kettle", config=CONFIG, limit=0)

    def test_popularity_signal_alone_orders_equal_text(self):
        rows = [
            doc("quiet-1", "Kettle", category="kitchen", popularity=0),
            doc("loud-1", "Kettle", category="kitchen", popularity=500),
        ]
        index = build_index(rows, config=CONFIG)
        results = search(index, "kettle", config=CONFIG)
        self.assertEqual(ids(results), ["loud-1", "quiet-1"])
        self.assertGreater(results[0]["score"], results[1]["score"])

    def test_recency_signal_alone_orders_equal_text(self):
        rows = [
            doc("stale-1", "Kettle", category="kitchen",
                updated_at="2024-06-01T09:00:00Z"),
            doc("fresh-1", "Kettle", category="kitchen",
                updated_at="2026-05-30T09:00:00Z"),
        ]
        index = build_index(rows, config=CONFIG)
        results = search(index, "kettle", config=CONFIG)
        self.assertEqual(ids(results), ["fresh-1", "stale-1"])
        self.assertGreater(results[0]["score"], results[1]["score"])

    def test_query_side_synonym_weight_contributes_score(self):
        rows = [doc("a-1", "Earphones", popularity=0)]
        index = build_index(rows, config=CONFIG)
        results = search(index, "earbuds", config=CONFIG, synonyms=SYNONYMS)
        self.assertEqual(ids(results), ["a-1"])
        self.assertGreater(results[0]["score"], 0.5)

    def test_seed_query_surfaces_expected_family(self):
        index = build_index(SEED, config=CONFIG, synonyms=SYNONYMS)
        top = ids(search(index, "wireless earbuds", config=CONFIG, synonyms=SYNONYMS, limit=5))
        self.assertIn("audio-001", top)
        self.assertTrue(all(item.startswith("audio") for item in top))


if __name__ == "__main__":
    unittest.main()
