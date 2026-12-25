"""Unit tests for pure-stdlib metrics, bootstrap, Levenshtein, and taxonomy helpers."""

from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

EXPERIMENTS_DIR = Path(__file__).resolve().parent
REPO_ROOT = EXPERIMENTS_DIR.parents[1]
sys.path.insert(0, str(EXPERIMENTS_DIR))

import metrics  # noqa: E402


class TestMetrics(unittest.TestCase):
    def test_normalize_text_nfc_and_whitespace(self) -> None:
        # 'й' composed vs decomposed (NFD)
        decomposed = "Маса  п\u2019ять\t\nкілограмів.  "
        self.assertEqual(metrics.normalize_text(decomposed), "Маса п’ять кілограмів.")

    def test_reconstruct_reference(self) -> None:
        spans = [
            {"start": 5, "end": 9, "targets": [{"text": "п’ять кілограмів"}, {"text": "5 кілограмів"}]}
        ]
        self.assertEqual(metrics.reconstruct_reference("Маса 5 кг.", spans, 0), "Маса п’ять кілограмів.")
        self.assertEqual(metrics.reconstruct_reference("Маса 5 кг.", spans, 1), "Маса 5 кілограмів.")

    def test_wer_and_cer_example_from_chapter_4_2(self) -> None:
        ed, ln = metrics.wer_counts("Маса п’ять кілограмів.", "Маса 5 кілограмів.")
        self.assertEqual((ed, ln), (1, 3))
        ced, cln = metrics.cer_counts("Маса п’ять кілограмів.", "Маса 5 кілограмів.")
        self.assertEqual(ced, 5)
        self.assertEqual(cln, len("Маса п’ять кілограмів."))

    def test_prf1_and_zero_denominator(self) -> None:
        self.assertIsNone(metrics.prf1(0, 0, 0)["f1"])
        self.assertAlmostEqual(metrics.prf1(3, 1, 1)["f1"], 0.75)

    def test_quantile_and_speedup(self) -> None:
        self.assertAlmostEqual(metrics.quantile([10.0, 20.0, 30.0, 40.0], 0.5), 25.0)
        sp = metrics.speedup_summary(100.0, 25.0)
        self.assertAlmostEqual(sp["speedup"], 4.0)
        self.assertAlmostEqual(sp["latency_reduction_pct"], 75.0)

    def test_paired_group_bootstrap_deterministic(self) -> None:
        groups = [f"g{i}" for i in range(20)]
        base = [0.0] * 10 + [1.0] * 10
        cand = [1.0] * 15 + [1.0] * 5
        ones = [1.0] * 20
        r1 = metrics.paired_group_bootstrap_diff(groups, base, ones, cand, ones, resamples=500, seed=42)
        r2 = metrics.paired_group_bootstrap_diff(groups, base, ones, cand, ones, resamples=500, seed=42)
        self.assertEqual(r1, r2)
        self.assertAlmostEqual(r1["point_diff"], 0.5)
        self.assertGreater(r1["ci_low"], 0.0)

    def test_lilnormalizer_taxonomy_mapping_complete(self) -> None:
        proto = metrics.load_protocol(REPO_ROOT / "Research/Data/Specifications/pre_test_protocol_v1.json")
        tm = proto["taxonomy_mapping"]
        self.assertEqual(metrics.map_engine_class("lilnormalizer_uk_v10", "ABBR", tm, profile="core"), ("ABBREVIATION", "direct_1_to_1"))
        self.assertEqual(metrics.map_engine_class("lilnormalizer_uk_v10", "DIGITS", tm, profile="core"), ("DIGIT", "direct_1_to_1"))
        self.assertEqual(metrics.map_engine_class("lilnormalizer_uk_v10", "LETTER", tm, profile="core"), ("LETTERS", "partial"))
        self.assertEqual(metrics.map_engine_class("lilnormalizer_uk_v10", "URL", tm, profile="extension"), ("ELECTRONIC", "many_to_1"))
        self.assertEqual(metrics.map_engine_class("lilnormalizer_uk_v10", "PERCENT", tm, profile="core"), ("PERCENT", "unmapped"))


if __name__ == "__main__":
    unittest.main()
