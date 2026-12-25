"""Synthetic ablation configuration tests (no runtime imports)."""
import sys
from pathlib import Path
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from compare_core_dev_ablation import LADDER, MIDDLE, options, stem, identity_key


class AblationTests(unittest.TestCase):
    def test_endpoints(self):
        self.assertEqual(stem("rules"), "B3")
        self.assertEqual(stem("hybrid_hard_lex"), "H1")
        self.assertEqual(len(MIDDLE), 8)

    def test_morphology(self):
        self.assertEqual(options("rules")["morphology_policy"], None)
        self.assertEqual(options("hybrid_none")["mode"], "hybrid_pll")
        self.assertEqual(options("hybrid_none")["morphology_policy"], "none")
        self.assertEqual(options("hybrid_hard")["morphology_policy"], "hard")

    def test_cumulative(self):
        features = ("integer_evidence", "temporal_realization", "compound_composition",
                    "numeric_context", "quantity_realization", "lexical_context")
        for feature in features:
            flags = [options(n)[feature] for n in LADDER]
            self.assertEqual(flags, sorted(flags))
            self.assertTrue(flags[-1])
        self.assertEqual(options("hybrid_hard_agreement")["morphology_strategy"], "agreement")

    def test_revision_only_identity_difference(self):
        self.assertEqual(identity_key({"revision":"a","grammar":"x"}),
                         identity_key({"revision":"b","grammar":"x"}))
        self.assertNotEqual(identity_key({"revision":"a","grammar":"x"}),
                            identity_key({"revision":"a","grammar":"y"}))

if __name__ == "__main__":
    unittest.main()
