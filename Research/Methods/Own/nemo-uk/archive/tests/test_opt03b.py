"""OPT-03B: real small Pynini graphs and unchanged baseline tie behavior."""
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from opt03b_path_reuse import shared_paths, PathReuse


class PathTests(unittest.TestCase):
    def compare(self, graph, text, maximum=8, delta=2.0):
        from nemo_text_processing.text_normalization.uk import hypothesis_analysis as ha
        from nemo_text_processing.text_normalization.uk import sentence_candidates as sc
        profile=ha.ReadingProfile.STRICT
        with patch.object(ha,"_classifier_for",return_value=graph), patch.object(sc,"_classifier_for",return_value=graph):
            args=(text,profile,None,None,maximum,delta)
            expected=ha._path_candidates(*args)
            actual=shared_paths(*args)
            self.assertEqual(expected,actual)
            with patch.object(ha.rewrite,"rewrite_lattice",wraps=ha.rewrite.rewrite_lattice) as calls:
                self.assertEqual(shared_paths(*args),expected)
                self.assertEqual(calls.call_count,1 if text.strip() else 0)

    def test_single(self):
        import pynini
        self.compare(pynini.cross("x","one"),"x")

    def test_ties_and_cutoff(self):
        import pynini
        graph=pynini.union(*(pynini.cross("x",s) for s in ("z","a","m","q")))
        for k in (1,2,3,8):
            self.compare(graph,"x",maximum=k)

    def test_weight_and_delta(self):
        import pynini
        from pynini.lib import pynutil
        graph=pynini.union(pynini.cross("x","z"),pynutil.add_weight(pynini.cross("x","a"),1.),
                           pynutil.add_weight(pynini.cross("x","b"),3.))
        self.compare(graph,"x",delta=1.5)

    def test_literal_and_empty(self):
        import pynini
        self.compare(pynini.cross(pynini.escape("[x]"),"literal"),"[x]")
        self.compare(pynini.cross("x","one"),"  ")

    def test_rewrite_error(self):
        import pynini
        from pynini.lib import rewrite
        from nemo_text_processing.text_normalization.uk import hypothesis_analysis as ha
        from nemo_text_processing.text_normalization.uk import sentence_candidates as sc
        graph=pynini.cross("x","one")
        with patch.object(ha,"_classifier_for",return_value=graph), patch.object(sc,"_classifier_for",return_value=graph):
            for fn in (ha._path_candidates,shared_paths):
                with self.assertRaises(rewrite.Error):
                    fn("y",ha.ReadingProfile.STRICT,None,None,8,2.)

    def test_counter(self):
        counter=PathReuse(lambda *a: ("original",False),reuse=False)
        counter("x",None,None,None,8,2.)
        counter(" ",None,None,None,8,2.)
        self.assertEqual(counter.stats()["calls"],2)
        self.assertEqual(counter.stats()["logical_classifier_compositions"],2)

if __name__=="__main__":
    unittest.main()
