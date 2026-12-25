"""Synthetic final supplementary exposure tests."""
import hashlib
import json
from pathlib import Path
import runpy
import tempfile
import unittest

M=runpy.run_path(str(Path(__file__).resolve().parents[1]/"scripts/export-final-test-exposure.py"))


class FinalExposureTests(unittest.TestCase):
    def test_scope(self):
        scope=M["selected_scope"](b'VALUES=(1,2)\ndef items():\n    for x in VALUES:\n        yield x\n',("VALUES",),"items")
        self.assertEqual(list(scope["items"]()),[1,2])

    def test_missing_scope(self):
        with self.assertRaises(ValueError):
            M["selected_scope"](b'def items():\n    pass\n',("VALUES",),"items")

    def test_csv_original_only(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/"r.csv"
            p.write_text('input,actual\n"5 кг","п’ять"\n',encoding="utf-8")
            self.assertEqual(list(M["csv_items"](p)),[{"id":"1","text":"5 кг"}])

    def test_csv_missing_input(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/"r.csv"
            p.write_text("actual\nx\n")
            with self.assertRaises(ValueError):
                list(M["csv_items"](p))

    def test_scale_hash(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            manifest=root/"manifest.json"
            manifest.write_text("{}")
            data=root/"train/data.jsonl"
            data.parent.mkdir()
            data.write_text('{"text":"x"}\n')
            sha=M["sha"]
            specs={"run":({"manifest.json":sha(manifest),"train/data.jsonl":sha(data)},
                          {"splits":{"train":{"records":1,"data_sha256":sha(data)}}})}
            self.assertEqual(M["scale_sources"](specs,[root])["run"]["train"][1],1)
            data.write_text("changed")
            with self.assertRaises(ValueError):
                M["scale_sources"](specs,[root])

    def test_reserved_guard(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/"a.jsonl"
            p.write_text('{"text":"x","reserved_split":"test"}\n')
            with self.assertRaises(ValueError):
                list(M["source_items"](p,"text"))

if __name__=="__main__":
    unittest.main()
