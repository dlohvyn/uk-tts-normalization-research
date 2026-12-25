"""OPT-01 synthetic accounting tests; no grammar or model inference."""
import sys
from pathlib import Path
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from profile_core_hybrid import Timings, delta, summarize

class ProfileTests(unittest.TestCase):
    def test_nested_exclusive(self):
        timer=Timings(iter([0.,1.,3.,5.]).__next__)
        with timer.measure("outer"):
            with timer.measure("inner"):
                pass
        self.assertEqual(timer.snapshot()["outer"]["exclusive_seconds"],3.)
        self.assertEqual(timer.snapshot()["inner"]["exclusive_seconds"],2.)
        self.assertEqual(timer.snapshot()["outer"]["inclusive_seconds"],5.)

    def test_error_propagated(self):
        timer=Timings(iter([0.,1.]).__next__)
        with self.assertRaisesRegex(ValueError,"original"):
            with timer.measure("provider"):
                raise ValueError("original")
        self.assertEqual(timer.snapshot()["provider"]["errors"],1)
        timer.reset()
        self.assertEqual(timer.snapshot(),{})

    def test_wrapper_return(self):
        timer=Timings(iter([0.,1.]).__next__)
        wrapped=timer.wrap(lambda a, *, b: a+b,"stage")
        self.assertEqual(wrapped(2,b=3),5)
        self.assertEqual(timer.snapshot()["stage"]["calls"],1)

    def test_delta(self):
        self.assertEqual(delta({"hits":2},{"hits":5}),{"hits":3})
        with self.assertRaises(ValueError):
            delta({"hits":5},{"hits":2})

    def test_summary(self):
        row={"seconds":2.,"stages":{"a":{"calls":1,"errors":0,"inclusive_seconds":1.,"exclusive_seconds":1.}},
             "workload":{"semantic_provider_calls":0,"parser_provider_calls":1,"pll_provider_calls":0,
                         "semantic_sources":{"evidence":1},"selection_reasons":{"singleton":1}}}
        s=summarize([row,row])
        self.assertEqual(s["stage_totals"]["a"]["exclusive_share"],.5)
        self.assertEqual(s["unattributed_seconds"],2.)
        self.assertEqual(s["routing_strata"]["parser_only"]["records"],2)
        self.assertEqual(s["semantic_sources"],{"evidence":2})

    def test_double_count_rejected(self):
        row={"seconds":1.,"stages":{"a":{"exclusive_seconds":2.}},"workload":{}}
        with self.assertRaises(ValueError):
            summarize([row])

if __name__=="__main__":
    unittest.main()
