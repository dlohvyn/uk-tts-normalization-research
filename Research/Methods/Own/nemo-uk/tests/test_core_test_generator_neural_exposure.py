"""Synthetic B3a tests; no private data."""
import json
from pathlib import Path
import random
import runpy
import tempfile
import unittest

M = runpy.run_path(str(Path(__file__).resolve().parents[1] / "scripts/export-generator-neural-exposure.py"))


class B3Tests(unittest.TestCase):
    def test_view_counts(self):
        self.assertEqual(len(M["VIEWS"]),14)
        self.assertEqual(sum(M["VIEWS"].values()),42211)

    def test_input_only(self):
        data = [{"id":"a","source":"x","output":"y"}]
        row = list(M["make_items"](data,"source"))[0]
        self.assertEqual(row["text"],"x")
        self.assertNotIn("output",row)

    def test_reserved(self):
        with self.assertRaises(ValueError):
            list(M["make_items"]([{"text":"x","reserved_split":"test"}],"text"))

    def test_missing_input(self):
        with self.assertRaises(ValueError):
            list(M["make_items"]([{"output":"x"}],"text"))

    def test_fixture_digest(self):
        source = b'LABELS=("A",)\nPLAIN=("x",)\ndef fixture(rng):\n    return PLAIN[0]+str(rng.randint(1,9)), []\n'
        rng = random.Random(23)
        rows = [("x"+str(rng.randint(1,9)),[]) for _ in range(8)]
        expected = M["digest"](json.dumps(rows).encode())
        self.assertEqual(M["fixture_rows"](source,23,1,expected),rows)
        with self.assertRaises(ValueError):
            M["fixture_rows"](source,23,1,"wrong")

    def test_emit_count(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)
            with self.assertRaises(ValueError):
                M["emit"](path,"bad","neural", [{"id":"1","text":"x"}],2,"x",{})
            self.assertEqual(list(path.iterdir()),[])

    def test_emit_integrity(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)
            e = M["emit"](path,"ok","neural",[{"id":"1","text":"x"}],1,"x",{})
            self.assertEqual(e["sha256"],M["sha"](path/"ok.jsonl"))
            self.assertEqual(e["records"],1)

if __name__ == "__main__":
    unittest.main()
