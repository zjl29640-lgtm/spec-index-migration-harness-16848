import unittest

from helpers import CONFIG
from search_migration import canonical_id, stem, tokenize


class CanonicalIdTests(unittest.TestCase):
    def test_messy_id_is_normalised(self):
        self.assertEqual(canonical_id("  Audio_001  "), "audio-001")
        self.assertEqual(canonical_id("Travel  Gear__Pro"), "travel-gear-pro")
        self.assertEqual(canonical_id("--Kitchen--099--"), "kitchen-099")

    def test_non_string_id_is_empty(self):
        self.assertEqual(canonical_id(None), "")
        self.assertEqual(canonical_id(42), "")


class StemTests(unittest.TestCase):
    def test_suffix_rules_in_order(self):
        self.assertEqual(stem("running"), "runn")
        self.assertEqual(stem("cushioned"), "cushion")
        self.assertEqual(stem("sealed"), "seal")
        self.assertEqual(stem("boxes"), "box")
        self.assertEqual(stem("shoes"), "sho")
        self.assertEqual(stem("earbuds"), "earbud")
        self.assertEqual(stem("glass"), "glass")
        self.assertEqual(stem("gas"), "gas")
        self.assertEqual(stem("king"), "king")


class TokenizeTests(unittest.TestCase):
    def test_accents_case_and_punctuation(self):
        self.assertEqual(tokenize("Café-Style EARBUDS!"), ["cafe", "style", "earbud"])

    def test_stopwords_dropped_before_stemming(self):
        self.assertEqual(
            tokenize("the earbuds for running", CONFIG["stopwords"]),
            ["earbud", "runn"],
        )

    def test_duplicates_and_order_preserved(self):
        self.assertEqual(tokenize("bass deep bass"), ["bass", "deep", "bass"])

    def test_non_string_input(self):
        self.assertEqual(tokenize(None), [])
        self.assertEqual(tokenize(7), [])


if __name__ == "__main__":
    unittest.main()
