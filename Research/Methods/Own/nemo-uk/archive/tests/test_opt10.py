"""Synthetic aggregation checks, no model load."""
import sys
from pathlib import Path
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from compare_opt10 import block_order, aggregate, VARIANTS

class Tests(unittest.TestCase):
    def test_balanced_order(self):
        orders=[block_order(i) for i in range(3)]
        for i in range(3):
            self.assertEqual(set(o[i] for o in orders),set(VARIANTS))
        self.assertEqual(block_order(3),block_order(0))

    def test_paired_aggregation(self):
        def report(mean):
            latency={"mean_ms":mean,"median_ms":mean,"p95_ms":mean,
                     "service_records_per_second":1000/mean}
            return {"warm":{"latency":latency},"empty_surface_cache":{"latency":latency},
                    "memory":{"after_empty_surface_cache":{"peak_host_rss_bytes":100}}}
        blocks=[{"reports":dict(zip(VARIANTS,map(report,vals)))}
                for vals in [(10,8,7),(20,10,10),(10,9,8)]]
        summary,paired=aggregate(blocks)
        self.assertEqual(summary["H2d"]["warm"]["process_mean_ms"],[8,10,9])
        self.assertAlmostEqual(paired["H1_to_H2d"]["warm"]["median_paired_reduction_pct"],20.)
        self.assertEqual(summary["H1"]["peak_host_rss_bytes_median"],100)

if __name__=="__main__":
    unittest.main()
