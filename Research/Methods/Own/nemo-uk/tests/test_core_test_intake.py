"""Synthetic sampling-contract checks. Never load the real TEST reserve."""
import hashlib
import importlib.util
from pathlib import Path
import unittest

path = Path(__file__).resolve().parents[1] / "scripts" / "prepare-core-test-intake.py"
spec = importlib.util.spec_from_file_location("intake", path)
intake = importlib.util.module_from_spec(spec)
spec.loader.exec_module(intake)


def fixture():
    result = []
    for source in intake.SOURCES:
        for i in range(4):
            raw = f"synthetic contract fixture {source} {i}"
            result.append({
                "id": f"{source}-{i}", "source": source,
                "reserved_split": "test",
                "document_id": f"{source}-doc-{i // 2}",
                "split_group_id": f"{source}-group-{i // 2}",
                "raw_text": raw,
                "raw_text_sha256": hashlib.sha256(raw.encode()).hexdigest(),
                "source_snapshot": "fixture",
                "archive_sha256": "fixture",
            })
    return result


class IntakeTests(unittest.TestCase):
    def test_order_independent_distinct_group_sampling(self):
        rows = fixture()
        first = intake.select(rows, quota=2)
        self.assertEqual(first, intake.select(reversed(rows), quota=2))
        self.assertEqual(len(first), 12)
        self.assertEqual(len({r["split_group_id"] for r in first}), 12)
        self.assertEqual(len({r["document_id"] for r in first}), 12)
        self.assertTrue(all("raw_text" not in r for r in first))

    def test_quota_shortfall_fails(self):
        with self.assertRaisesRegex(ValueError, "Insufficient"):
            intake.select(fixture(), quota=3)

    def test_reject_wrong_split(self):
        rows = fixture()
        rows[0]["reserved_split"] = "validation"
        with self.assertRaisesRegex(ValueError, "identity"):
            intake.select(rows, quota=2)

    def test_reject_modified_text(self):
        rows = fixture()
        rows[0]["raw_text"] += " changed"
        with self.assertRaisesRegex(ValueError, "digest"):
            intake.select(rows, quota=2)

    def test_reject_duplicate_id(self):
        rows = fixture()
        with self.assertRaisesRegex(ValueError, "identity"):
            intake.select(rows + [rows[0]], quota=2)


if __name__ == "__main__":
    unittest.main()
