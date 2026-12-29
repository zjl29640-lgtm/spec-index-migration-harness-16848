import copy
import hashlib
import json
import unittest

from helpers import CONFIG, SEED, SYNONYMS, doc
from search_migration import build_index


class SeedBuildTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.index = build_index(SEED, config=CONFIG, synonyms=SYNONYMS)

    def test_version_and_manifest_counts(self):
        manifest = self.index["manifest"]
        self.assertEqual(self.index["version"], 2)
        self.assertEqual(manifest["input_count"], 66)
        self.assertEqual(manifest["indexed_count"], 61)
        self.assertEqual(manifest["dropped"], {"deleted": 1, "malformed": 3, "duplicate": 1})

    def test_duplicate_winner_is_newer_row(self):
        record = self.index["documents"]["audio-001"]
        self.assertEqual(record["title"], "Wireless Earbuds Renewed")
        self.assertEqual(record["popularity"], 900)

    def test_deleted_and_malformed_rows_absent(self):
        self.assertNotIn("audio-099", self.index["documents"])
        self.assertNotIn("kitchen-099", self.index["documents"])

    def test_accented_row_indexed_with_clamped_popularity(self):
        record = self.index["documents"]["travel-099"]
        self.assertEqual(record["popularity"], 0)
        self.assertEqual(record["updated_at"], "1970-01-01T00:00:00Z")
        self.assertIn("cafe", record["term_weights"])

    def test_shards_cover_every_document_once(self):
        flat = [doc_id for shard in self.index["shards"] for doc_id in shard]
        self.assertEqual(sorted(flat), sorted(self.index["documents"]))
        self.assertEqual(len(self.index["shards"]), CONFIG["shard_count"])
        self.assertEqual(sum(self.index["manifest"]["shard_counts"]), 61)
        for shard in self.index["shards"]:
            self.assertEqual(shard, sorted(shard))

    def test_checksum_is_stable_and_order_insensitive(self):
        again = build_index(list(reversed(SEED)), config=CONFIG, synonyms=SYNONYMS)
        self.assertEqual(again["manifest"]["checksum"], self.index["manifest"]["checksum"])
        self.assertEqual(len(self.index["manifest"]["checksum"]), 64)


class DedupeRuleTests(unittest.TestCase):
    def test_tie_goes_to_popularity_then_later_row(self):
        rows = [
            doc("item-1", "First title", popularity=10),
            doc("ITEM_1", "Popular title", popularity=50),
            doc("item 1", "Later title", popularity=50),
        ]
        index = build_index(rows, config=CONFIG)
        self.assertEqual(index["documents"]["item-1"]["title"], "Later title")
        self.assertEqual(index["manifest"]["dropped"]["duplicate"], 2)

    def test_older_row_never_replaces_newer(self):
        rows = [
            doc("item-1", "Newer", updated_at="2026-05-02T09:00:00Z"),
            doc("item-1", "Older", popularity=999, updated_at="2026-05-01T09:00:00Z"),
        ]
        index = build_index(rows, config=CONFIG)
        self.assertEqual(index["documents"]["item-1"]["title"], "Newer")

    def test_deleted_checked_after_malformed(self):
        rows = [doc("", "", deleted=True), doc("gone-1", "Gone", deleted=True)]
        index = build_index(rows, config=CONFIG)
        self.assertEqual(index["manifest"]["dropped"]["malformed"], 1)
        self.assertEqual(index["manifest"]["dropped"]["deleted"], 1)


class WeightAndIdfTests(unittest.TestCase):
    def test_field_boosts_and_synonym_expansion(self):
        rows = [doc("a-1", "Earbuds", body="earbuds case", tags=["earbuds"])]
        index = build_index(rows, config=CONFIG, synonyms=SYNONYMS)
        weights = index["documents"]["a-1"]["term_weights"]
        self.assertEqual(weights["earbud"], 6.0)
        self.assertEqual(weights["earphon"], 3.0)
        self.assertEqual(weights["headphon"], 3.0)
        self.assertEqual(weights["case"], 1.0)

    def test_dict_synonyms_expand_both_ways(self):
        rows = [doc("a-1", "Sofa"), doc("a-2", "Couch")]
        index = build_index(rows, config=CONFIG, synonyms={"sofa": ["couch"]})
        self.assertIn("couch", index["documents"]["a-1"]["term_weights"])
        self.assertIn("sofa", index["documents"]["a-2"]["term_weights"])

    def test_idf_rewards_rare_terms(self):
        rows = [doc("a-1", "common rare"), doc("a-2", "common"), doc("a-3", "common")]
        index = build_index(rows, config=CONFIG)
        self.assertGreater(index["idf"]["rare"], index["idf"]["common"])

    def test_defaults_for_missing_fields(self):
        index = build_index([{"id": "x-1", "title": "Solo"}], config=CONFIG)
        record = index["documents"]["x-1"]
        self.assertEqual(record["category"], "uncategorised")
        self.assertEqual(record["locale"], "und")
        self.assertEqual(record["popularity"], 0)

    def test_empty_input_and_bad_shard_count(self):
        index = build_index([], config=CONFIG)
        self.assertEqual(index["manifest"]["indexed_count"], 0)
        self.assertEqual(index["idf"], {})
        with self.assertRaises(ValueError):
            build_index([], config=dict(CONFIG, shard_count=0))

    def test_checksum_matches_specified_payload(self):
        rows = [doc("b-2", "Kettle", category="kitchen"),
                doc("a-1", "Earbuds", popularity=10)]
        index = build_index(rows, config=CONFIG)
        payload = [
            {field: index["documents"][key][field] for field in
             ("id", "category", "locale", "popularity", "updated_at",
              "shard", "term_weights")}
            for key in sorted(index["documents"])
        ]
        expected = hashlib.sha256(json.dumps(
            payload, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
        self.assertEqual(index["manifest"]["checksum"], expected)

    def test_input_rows_are_not_mutated(self):
        rows = copy.deepcopy(SEED[:5])
        snapshot = copy.deepcopy(rows)
        build_index(rows, config=CONFIG, synonyms=SYNONYMS)
        self.assertEqual(rows, snapshot)


if __name__ == "__main__":
    unittest.main()
