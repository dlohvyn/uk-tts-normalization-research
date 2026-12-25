"""DEV comparison contract tests; no model imports/inference."""
import sys
from pathlib import Path
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from compare_core_dev import distance, best_distance, score_rows, partition


class ComparisonTests(unittest.TestCase):
    def test_distance(self):
        self.assertEqual(distance("kitten", "sitting"), 3)
        self.assertEqual(distance([], ["x"]), 1)

    def test_accepted_alternative(self):
        self.assertEqual(best_distance("two words", ["other", "two words"], str.split), (0, 2))

    def test_tie(self):
        self.assertEqual(best_distance("a", ["", "a b"], str.split), (1, 2))

    def test_scoring(self):
        inputs = [{"id":"a"}, {"id":"b"}]
        refs = [{"id":"a","accepted_outputs":["two words","other words"]},
                {"id":"b","accepted_outputs":["x"]}]
        preds = [{"id":"a","output":"other words"},{"id":"b","output":"y"}]
        metrics, paired = score_rows(inputs, refs, preds)
        self.assertEqual(metrics["exact_sentence"]["value"], .5)
        self.assertEqual(metrics["wer"]["numerator"], 1)
        self.assertEqual(metrics["wer"]["denominator"], 3)
        self.assertEqual(paired, {"a":True,"b":False})
        self.assertIsNone(metrics["native_span_metrics"])

    def test_order_guard(self):
        with self.assertRaises(ValueError):
            score_rows([{"id":"a"}],[{"id":"a"}],[{"id":"b"}])

    def test_partition(self):
        row = {"id":"a","split":"calibration","text":"x","targets":[],
               "accepted_outputs":["x"],"family":"f","review_status":"provisional",
               "format_locale":"uk-UA"}
        inputs, refs, excluded = partition([row, {**row,"id":"b","split":"validation"}])
        self.assertEqual(inputs,[{"id":"a","text":"x","format_locale":"uk-UA"}])
        self.assertEqual(len(refs),1)
        self.assertEqual(excluded,[])

if __name__ == "__main__":
    unittest.main()
