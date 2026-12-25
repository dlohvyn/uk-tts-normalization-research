"""Synthetic exposure audit tests using local fixtures."""
import hashlib
import json
import runpy
import tempfile
import unittest
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
EXPOSURE = runpy.run_path(str(SCRIPTS / "audit-core-test-exposure.py"))
Index, audit = EXPOSURE["Index"], EXPOSURE["audit"]
EXPOSURE_EXPORT = runpy.run_path(str(SCRIPTS / "export-core-test-exposure.py"))
extract, export_one, git_blob = EXPOSURE_EXPORT["extract"], EXPOSURE_EXPORT["export_one"], EXPOSURE_EXPORT["git_blob"]
EXPOSURE_REVIEW = runpy.run_path(str(SCRIPTS / "prepare-core-test-exposure-review.py"))
EXPOSURE_SURVEY = runpy.run_path(str(SCRIPTS / "survey-core-test-exposure.py"))


class ExposureTests(unittest.TestCase):
    def setUp(self):
        self.samples = [{"sample_id": "s1", "raw_text": "а б в г ґ д е є ж з и і ї й",
                         "document_id": "d1", "split_group_id": "g1"},
                        {"sample_id": "s2", "raw_text": "ЇЖА   ДЛЯ ТЕСТУ",
                         "document_id": "d2", "split_group_id": "g2"}]
        self.index = Index(self.samples)

    def test_fold_exact(self):
        self.assertIn("exact", self.index.match({"text": "і\u0308жа для тесту"})["s2"])

    def test_provenance_alias(self):
        matches = self.index.match({"text": "інший текст", "document_aliases": ["d1"],
                                    "group_aliases": ["g2"]})
        self.assertEqual(matches["s1"], {"document"})
        self.assertEqual(matches["s2"], {"group"})

    def test_passage(self):
        result = self.index.match({"text": "префікс а б в г ґ д е є ж з и і суфікс"})
        self.assertIn("passage", result["s1"])

    def test_shingle(self):
        result = self.index.match({"text": "а б в г ґ д е є"})
        self.assertEqual(result["s1"], {"shingle"})

    def test_short_match_not_shingle(self):
        self.assertFalse(self.index.match({"text": "а б в г ґ д е"}))

    def test_unrelated(self):
        self.assertFalse(self.index.match({"text": "новий незалежний приклад"}))

    def test_report_and_integrity(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            ledger = base / "sample.jsonl"
            ledger.write_text(json.dumps({"id": "e1", "text": "їжа для тесту"}) + "\n")
            entry = {"id": "l1", "role": "nemo", "path": ledger.name, "records": 1,
                     "sha256": hashlib.sha256(ledger.read_bytes()).hexdigest(),
                     "provenance": "synthetic fixture"}
            manifest = base / "manifest.json"
            payload = {"schema": "tn-exposure-ledgers-1", "missing": ["more"], "ledgers": [entry]}
            manifest.write_text(json.dumps(payload))
            report = audit(self.samples, manifest)
            self.assertEqual(report["summary"]["flagged_samples"], 1)
            self.assertEqual(report["summary"]["missing_role_count"], 6)
            self.assertFalse(report["summary"]["annotation_release_authorized"])
            self.assertNotIn("raw_text", json.dumps(report))
            entry["records"] = 2
            manifest.write_text(json.dumps(payload))
            with self.assertRaises(ValueError):
                audit(self.samples, manifest)
            entry["records"] = 1
            manifest.write_text(json.dumps(payload))
            ledger.write_text("modified")
            with self.assertRaises(ValueError):
                audit(self.samples, manifest)

    def test_empty_inventory_is_not_clearance(self):
        with tempfile.TemporaryDirectory() as tmp:
            manifest = Path(tmp) / "manifest.json"
            manifest.write_text(json.dumps({"schema": "tn-exposure-ledgers-1",
                                            "missing": ["all"], "ledgers": []}))
            report = audit(self.samples, manifest)
            self.assertEqual(report["summary"]["missing_role_count"], 7)
            self.assertFalse(report["summary"]["annotation_release_authorized"])


class ExportTests(unittest.TestCase):
    def test_original_text(self):
        rows = list(extract({"id": "a", "text": "  3 кг ", "normalized_text": "три"},
                            "text", 1))
        self.assertEqual(rows[0]["text"], "  3 кг ")
        self.assertEqual(rows[0]["source_id"], "a")

    def test_legacy_variants(self):
        rows = list(extract({"id": "a", "original_text": "3 кг", "raw_original_text": "3  кг",
                             "split_group_id": "g"}, "legacy", 1))
        self.assertEqual([r["text"] for r in rows], ["3 кг", "3  кг"])
        self.assertEqual(rows[1]["split_group_id"], "g")
        self.assertEqual(len({r["id"] for r in rows}), 2)

    def test_legacy_duplicate(self):
        self.assertEqual(len(list(extract({"id": "a", "original_text": "x",
                                          "raw_original_text": "x"}, "legacy", 1))), 1)

    def test_parts(self):
        row = {"id": "a", "parts": ["На ", {"surface": "5", "spoken": "п'ять"}, "."]}
        self.assertEqual(list(extract(row, "parts", 1))[0]["text"], "На 5.")

    def test_prediction_source(self):
        row = {"id": "a", "source": "5", "marked": "CARDINAL"}
        self.assertEqual(list(extract(row, "source", 1))[0]["text"], "5")

    def test_reserve_guard(self):
        for split in ("test", "unknown"):
            with self.assertRaises(ValueError):
                list(extract({"id": "a", "reserved_split": split, "raw_text": "x"}, "reserve", 1))
        with self.assertRaises(ValueError):
            git_blob(Path("."), "0"*40, "data/test-reserve.jsonl")

    def test_probe_input_without_id(self):
        row = {"input": "Маса 5 кг.", "output": "Маса п’ять кілограмів."}
        result = list(extract(row, "probe", 7))[0]
        self.assertEqual(result["text"], row["input"])
        self.assertEqual(result["source_id"], "probe-line:7")
        self.assertEqual(result["source_id_origin"], "derived_from_source_line")
        self.assertNotIn("output", result)

    def test_invalid_input(self):
        with self.assertRaises(ValueError):
            list(extract({"id": "a", "text": ""}, "text", 1))

    def test_hash_count_and_no_overwrite(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            raw = b'{"id":"a","text":"x"}\n{"id":"a","text":"y"}\n'
            report = export_one(raw, "text", base, "l", "nemo", "fixture", 2)
            self.assertEqual(report["records"], 2)
            rows = [json.loads(s) for s in (base / "l.jsonl").read_text().splitlines()]
            self.assertNotEqual(rows[0]["id"], rows[1]["id"])
            self.assertEqual(report["sha256"], EXPOSURE_EXPORT["digest"]((base / "l.jsonl").read_bytes()))
            with self.assertRaises(FileExistsError):
                export_one(raw, "text", base, "l", "nemo", "fixture")
            with self.assertRaises(ValueError):
                export_one(raw, "text", base, "m", "nemo", "fixture", 1)


class ReviewTests(unittest.TestCase):
    def test_metrics(self):
        text = "one two three four five six seven eight nine ten eleven twelve"
        r = EXPOSURE_REVIEW["metrics"]("prefix " + text, text + " suffix")
        self.assertEqual(r["longest_shared_token_count"], 12)
        self.assertEqual(r["shared_shingles"], 8)
        self.assertEqual(r["containment_denominator"], 9)

    def test_short_text(self):
        self.assertIsNone(EXPOSURE_REVIEW["metrics"]("one", "two")["containment"])

    def test_grouping_and_counts(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            text = "one two three four five six seven eight nine ten eleven twelve"
            path = base / "ledger.jsonl"
            path.write_text("".join(json.dumps({"id": str(i), "text": text}) + "\n" for i in (1,2)))
            manifest = {"_path": base / "manifest.json", "ledgers": [
                {"id": "l", "path": path.name, "sha256": EXPOSURE_REVIEW["sha"](path),
                 "role": "legacy", "provenance": "synthetic"}]}
            samples = [{"sample_id":"a","source":"fiction","document_id":"d",
                        "split_group_id":"g","raw_text":text}]
            report = {"summary":{"flagged_samples":1},"findings":[
                {"sample_id":"a","ledger":"l","row_id":str(i),"reasons":["passage"]}
                for i in (1,2)]}
            cases = EXPOSURE_REVIEW["assemble"](samples, manifest, report)
            self.assertEqual(len(cases[0]["evidence"]),1)
            self.assertEqual(len(cases[0]["evidence"][0]["occurrences"]),2)
            self.assertEqual(cases[0]["decision"],"PENDING")
            self.assertEqual(EXPOSURE_REVIEW["summarize"](cases)["flagged_by_role"],{"legacy":1})
            path.write_text("changed")
            with self.assertRaises(ValueError):
                EXPOSURE_REVIEW["assemble"](samples, manifest, report)

    def test_report_binding(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "manifest"
            p.write_text("fixture")
            actual = {k: [] for k in ("summary","findings","ledgers","missing_roles","declared_missing")}
            saved = {**actual,"intake_sha256":EXPOSURE_REVIEW["sha"](p),"ledger_manifest_sha256":EXPOSURE_REVIEW["sha"](p)}
            EXPOSURE_REVIEW["validate_report"](saved,actual,p,p)
            saved["findings"] = [1]
            with self.assertRaises(ValueError):
                EXPOSURE_REVIEW["validate_report"](saved,actual,p,p)

    def test_private_no_overwrite(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp)/"review.json"
            EXPOSURE_REVIEW["write_private"](p,{"fixture":True})
            with self.assertRaises(FileExistsError):
                EXPOSURE_REVIEW["write_private"](p,{})


class SurveyTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.base = Path(self.tmp.name)
        self.dissertation = self.base / "repo"
        self.legacy = self.base / "legacy"
        self.dissertation.mkdir()
        self.legacy.mkdir()
        self.path = self.dissertation / "source.jsonl"
        self.path.write_text('{"id":"secret-id","text":"secret text"}\n', encoding="utf-8")
        self.entry = {"path": "source.jsonl", "records": 1,
                      "sha256": hashlib.sha256(self.path.read_bytes()).hexdigest()}

    def inspect(self, entry=None, covered=()):
        return EXPOSURE_SURVEY["inspect"](entry or self.entry, self.dissertation, self.legacy, set(covered))

    def test_schema_only(self):
        r = self.inspect()
        self.assertEqual(r["status"], "verified_needs_adapter")
        self.assertEqual(r["schema_counts"], {"text:str|id:str": 1})
        self.assertNotIn("secret", json.dumps(r))

    def test_covered_identity(self):
        self.path.unlink()
        self.assertEqual(self.inspect(covered=[(self.entry["sha256"], 1)])["status"],
                         "covered_by_source_identity")

    def test_missing(self):
        self.path.unlink()
        self.assertEqual(self.inspect()["status"], "missing")

    def test_hash_mismatch(self):
        self.path.write_text("modified")
        self.assertEqual(self.inspect()["status"], "hash_mismatch")

    def test_count_mismatch(self):
        self.assertEqual(self.inspect({**self.entry, "records": 2})["status"],
                         "count_or_integrity_mismatch")

    def test_legacy_root(self):
        self.assertEqual(EXPOSURE_SURVEY["safe_source"]("../text-normalization-dataset/a.jsonl",
                                          self.dissertation, self.legacy), (self.legacy / "a.jsonl").resolve())

    def test_guard(self):
        for name in ("../elsewhere.jsonl", "data/test-reserve.jsonl", "/a.jsonl"):
            with self.assertRaises(ValueError):
                EXPOSURE_SURVEY["safe_source"](name, self.dissertation, self.legacy)
        with self.assertRaises(ValueError):
            EXPOSURE_SURVEY["schema"]({"reserved_split": "test", "raw_text": "not for exposure"})

    def test_ledger_hash_and_count(self):
        path = self.base / "ledger.jsonl"
        path.write_text('{"id":"a","text":"fixture"}\n')
        entry = {"id": "l", "path": path.name, "sha256": EXPOSURE_SURVEY["sha"](path), "records": 1,
                 "source_sha256": self.entry["sha256"], "source_records": 1}
        manifest = self.base / "manifest.json"
        manifest.write_text(json.dumps({"schema":"tn-exposure-ledgers-1",
                                        "extraction_failures":[], "ledgers":[entry]}))
        self.assertEqual(EXPOSURE_SURVEY["covered_sources"](manifest), {(self.entry["sha256"], 1)})
        path.write_text("changed")
        with self.assertRaises(ValueError):
            EXPOSURE_SURVEY["covered_sources"](manifest)


if __name__ == "__main__":
    unittest.main()
