"""Synthetic historical audit tests using local fixtures."""
import hashlib
import io
import json
import runpy
import tempfile
import unittest
from pathlib import Path
from subprocess import CompletedProcess
from unittest.mock import patch

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
HISTORICAL_EXPORT = runpy.run_path(str(SCRIPTS / "export-historical-test-exposure.py"))
direct, extract_file = HISTORICAL_EXPORT["direct"], HISTORICAL_EXPORT["extract_file"]
HISTORICAL_RECONCILE = runpy.run_path(str(SCRIPTS / "reconcile-historical-test-exposure.py"))
HISTORICAL_RECOVERY = runpy.run_path(str(SCRIPTS / "recover-historical-test-exposure.py"))
SCALE_DISCOVERY = runpy.run_path(str(SCRIPTS / "find-historical-scale-runs.py"))


class HistoricalTests(unittest.TestCase):
    def test_original_sample(self):
        row = {"sample_id":"a","original_text":"  5 кг ","document_id":"d",
               "split_group_id":None,"normalized_text":"п'ять"}
        item = direct(row, 1)[0]
        self.assertEqual(item["text"], row["original_text"])
        self.assertEqual(item["original_sample_id"], "a")
        self.assertEqual(item["document_id"], "d")
        self.assertNotIn("split_group_id", item)

    def test_variants(self):
        row = {"original_text":"5 кг", "raw_original_text":"5  кг", "text":"5 кг"}
        self.assertEqual([x["text"] for x in direct(row, 2)], ["5 кг", "5  кг"])

    def test_metadata_is_not_input(self):
        self.assertEqual(direct({"id":"a","spans":[{"text":"target"}]}, 1), [])
        self.assertEqual(direct({"source":{"text":"unknown"}}, 1), [])

    def test_reserved_guard(self):
        with self.assertRaises(ValueError):
            direct({"reserved_split":"test","text":"x"}, 1)

    def test_schema_privacy(self):
        result = HISTORICAL_EXPORT["unresolved_shape"]({"id":"secret-id","source":{"ref":"secret-ref","secret-key":"secret"}})
        self.assertEqual(result, "id:str|source:dict|source.ref:str")

    def test_mixed_artifact(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            path = base / "source.jsonl"
            path.write_text('{"sample_id":"a","original_text":"5 кг"}\n{"id":"b","spans":[]}\n',encoding="utf-8")
            entry = {"path":"source.jsonl","expected_sha256":HISTORICAL_EXPORT["sha"](path),"expected_records":2}
            ledger, info = extract_file(path, entry, base, "test-ledger")
            self.assertEqual(ledger["records"], 1)
            self.assertEqual(ledger["covered_source_records"], 1)
            self.assertEqual(info["unresolved_rows"], 1)
            self.assertEqual(ledger["sha256"], HISTORICAL_EXPORT["sha"](base / "test-ledger.jsonl"))

    def test_metadata_only(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            path = base / "source.jsonl"
            path.write_text('{"id":"a"}\n',encoding="utf-8")
            entry = {"path":"source.jsonl","expected_sha256":HISTORICAL_EXPORT["sha"](path),"expected_records":1}
            ledger, info = extract_file(path, entry, base, "test-ledger")
            self.assertIsNone(ledger)
            self.assertEqual(info["unresolved_rows"], 1)
            self.assertFalse((base / "test-ledger.jsonl").exists())

    def test_integrity(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            path = base / "source.jsonl"
            path.write_text('{"text":"x"}\n',encoding="utf-8")
            entry = {"path":"source.jsonl","expected_sha256":HISTORICAL_EXPORT["sha"](path),"expected_records":2}
            with self.assertRaises(ValueError):
                extract_file(path, entry, base, "test-ledger")
            self.assertFalse((base / "test-ledger.jsonl").exists())
            self.assertFalse((base / "test-ledger.partial").exists())


class ReconcileTests(unittest.TestCase):
    def test_nested(self):
        row = {"record":{"sample_id":"a","original_text":" 5 кг ","document_id":"d",
                         "normalized_text":"п'ять"}}
        value = HISTORICAL_RECONCILE["nested"](row, 4)[0]
        self.assertEqual(value["text"], " 5 кг ")
        self.assertEqual(value["original_sample_id"], "a")
        self.assertEqual(value["document_id"], "d")

    def test_nested_invalid(self):
        for row in ({"record":{"normalized_text":"x"}}, {"reserved_split":"test","record":{"original_text":"x"}}):
            with self.assertRaises(ValueError):
                HISTORICAL_RECONCILE["nested"](row, 1)

    def test_join_unique(self):
        index = {"a":{("5 кг","d",None):[{"path":"silver","line":1}]}}
        status, values = HISTORICAL_RECONCILE["joined"]({"sample_id":"a"}, 7, index)
        self.assertEqual(status,"resolved")
        self.assertEqual(values[0]["text"],"5 кг")
        self.assertEqual(values[0]["document_id"],"d")

    def test_join_unmatched(self):
        self.assertEqual(HISTORICAL_RECONCILE["joined"]({"sample_id":"a"},1,{}),("unmatched",[]))

    def test_join_ambiguous(self):
        index = {"a":{("x","d",None):[],("y","d",None):[]}}
        self.assertEqual(HISTORICAL_RECONCILE["joined"]({"sample_id":"a"},1,index),("ambiguous",[]))

    def test_provenance_conflict(self):
        index = {"a":{("x","d",None):[]}}
        self.assertEqual(HISTORICAL_RECONCILE["joined"]({"sample_id":"a","document_id":"e"},1,index),("provenance_conflict",[]))

    def test_index_scoped_and_duplicate(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "silver.jsonl"
            raw = [{"sample_id":"a","original_text":"x","document_id":"d"},
                   {"sample_id":"b","original_text":"y"},
                   {"sample_id":"a","original_text":"x","document_id":"d"}]
            path.write_text("".join(json.dumps(r)+"\n" for r in raw))
            e = {"path":"silver","expected_records":3,"expected_sha256":HISTORICAL_RECONCILE["sha"](path)}
            index = HISTORICAL_RECONCILE["silver_index"]([(path,e)],{"a"})
            self.assertEqual(set(index),{"a"})
            self.assertEqual(len(index["a"]),1)
            self.assertEqual(len(next(iter(index["a"].values()))),2)

    def test_export_accounting(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            path = base / "log.jsonl"
            path.write_text('{"sample_id":"a"}\n{"sample_id":"b"}\n')
            e = {"path":"log","expected_records":2,"expected_sha256":HISTORICAL_RECONCILE["sha"](path)}
            ledger, counts = HISTORICAL_RECONCILE["export_rows"](path,e,base,"log-ledger","silver_log_join",
                                               {"a":{("x",None,None):[]}})
            self.assertEqual(counts,{"resolved":1,"unmatched":1})
            self.assertEqual(ledger["records"],1)
            self.assertEqual(ledger["unresolved_source_records"],1)


class RecoveryTests(unittest.TestCase):
    def test_orig_text(self):
        row = {"id":"a","orig_text":" 5 кг ","normalized_text":"п'ять"}
        result = HISTORICAL_RECOVERY["orig_text"](row, 1)
        self.assertEqual(result[0]["text"], " 5 кг ")
        self.assertEqual(result[0]["original_id"], "a")

    def test_no_target_inference(self):
        self.assertEqual(HISTORICAL_RECOVERY["orig_text"]({"id":"a","spans":[{"text":"x"}]}, 1), [])

    def test_reserved_guard(self):
        with self.assertRaises(ValueError):
            HISTORICAL_RECOVERY["orig_text"]({"reserved_split":"test","orig_text":"x"},1)

    def test_git_guard(self):
        with patch("subprocess.run") as run:
            self.assertIsNone(HISTORICAL_RECOVERY["recover_git"]({"path":"outside.jsonl"},Path(".")))
            run.assert_not_called()

    def test_git_hash(self):
        raw = b'{"id":"a","orig_text":"x"}\n'
        entry = {"path":"project/dataset-formation/dev/a.jsonl",
                 "expected_sha256":hashlib.sha256(raw).hexdigest()}
        with patch("subprocess.run", return_value=CompletedProcess([],0,raw,b"")):
            self.assertEqual(HISTORICAL_RECOVERY["recover_git"](entry,Path("."))[0],raw)
        with patch("subprocess.run", return_value=CompletedProcess([],0,b"other",b"")):
            self.assertIsNone(HISTORICAL_RECOVERY["recover_git"](entry,Path(".")))

    def test_skip_prior_direct(self):
        raw = b'{"text":"old"}\n{"orig_text":"new"}\n{"id":"unknown"}\n'
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            entry = {"path":"a","expected_records":3,"expected_sha256":hashlib.sha256(raw).hexdigest()}
            ledger, info = HISTORICAL_RECOVERY["extract"](io.BytesIO(raw),entry,out,"fixture","unresolved_orig_text",{})
            self.assertEqual(info["counts"],{"source_rows":3,"previously_exported":1,"resolved":1,"unresolved":1})
            self.assertEqual(ledger["records"],1)

    def test_recovered_direct_and_legacy(self):
        raw = b'{"text":"direct"}\n{"orig_text":"legacy"}\n'
        with tempfile.TemporaryDirectory() as tmp:
            entry = {"path":"a","expected_records":2,"expected_sha256":hashlib.sha256(raw).hexdigest()}
            ledger, info = HISTORICAL_RECOVERY["extract"](io.BytesIO(raw),entry,Path(tmp),"fixture","recovered_git",{})
            self.assertEqual(ledger["records"],2)
            self.assertEqual(info["counts"]["resolved"],2)

    def test_count_failure(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            entry = {"path":"a","expected_records":2,"expected_sha256":"x"}
            with self.assertRaises(ValueError):
                HISTORICAL_RECOVERY["extract"](io.BytesIO(b'{"orig_text":"x"}\n'),entry,out,"fixture","recovered_git",{})
            self.assertEqual(list(out.iterdir()),[])


class SearchTests(unittest.TestCase):
    def test_exact_manifest_and_payload(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            folder = root / "arbitrary-name"
            folder.mkdir()
            manifest = folder / "manifest.json"
            manifest.write_text("{}")
            data = folder / "train/data.jsonl"
            data.parent.mkdir()
            data.write_text('{"text":"fixture"}\n')
            sha = SCALE_DISCOVERY["sha"]
            specs = {"run": ({"manifest.json": sha(manifest), "train/data.jsonl": sha(data)},
                             {"splits": {"train": {"records": 1, "data_sha256": sha(data)}}})}
            r = SCALE_DISCOVERY["locate"]([root], specs)
            self.assertEqual(r["verified_runs"], ["run"])
            data.unlink()
            r = SCALE_DISCOVERY["locate"]([root], specs)
            self.assertEqual(r["unverified_runs"], ["run"])
            self.assertEqual(r["matches"][0]["status"], "MANIFEST_MATCH_PAYLOAD_MISSING_OR_CHANGED")


if __name__ == "__main__":
    unittest.main()
