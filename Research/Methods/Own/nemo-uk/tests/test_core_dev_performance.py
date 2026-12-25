"""Synthetic performance protocol tests; no model loading."""
import sys
from pathlib import Path
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from benchmark_core_dev_comparison import order, stats, benchmark_pass

class PerfTests(unittest.TestCase):
    def test_order(self):
        self.assertEqual(sorted(order(185,0)),list(range(185)))
        self.assertEqual(order(185,1),order(185,1))
        self.assertNotEqual(order(185,0),order(185,1))
    def test_statistics(self):
        r=stats([.001,.002,.003,.004])
        self.assertAlmostEqual(r["median_ms"],2.5)
        self.assertAlmostEqual(r["p95_ms"],4)
        self.assertAlmostEqual(r["service_records_per_second"],400)
    def test_bad_times(self):
        for values in ([],[-1],[float("nan")],[0]):
            with self.assertRaises(ValueError):
                stats(values)
    def test_output_drift(self):
        with self.assertRaises(ValueError):
            benchmark_pass(lambda r:"wrong",[{}],["right"],[0],lambda:None)
    def test_sync(self):
        calls=[]
        r=benchmark_pass(lambda r:r["text"],[{"text":"x"}],["x"],[0],lambda:calls.append(1))
        self.assertEqual(len(r),1)
        self.assertEqual(len(calls),2)
if __name__=="__main__":
    unittest.main()
