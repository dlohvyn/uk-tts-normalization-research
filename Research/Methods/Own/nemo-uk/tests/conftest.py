"""Record actual normalization results from regression tests (serial pytest)."""
import csv
from dataclasses import asdict
import json
import os
from pathlib import Path

import pytest

REPORT = Path(os.environ.get("UK_TN_REPORT_DIR") or (Path(__file__).resolve().parents[1] / "outputs")) / "normalization-results.csv"
CANDIDATES = REPORT.with_name("candidate-results.jsonl")
COLUMNS = ("test_id", "kind", "input", "expected", "actual", "status", "error")


def pytest_sessionstart(session):
    REPORT.parent.mkdir(parents=True, exist_ok=True)
    with REPORT.open("w", encoding="utf-8", newline="") as stream:
        csv.writer(stream).writerow(COLUMNS)
    CANDIDATES.write_text("", encoding="utf-8")


@pytest.fixture
def check_normalization(request):
    """Record actual values before asserting, including exceptions and mismatches."""
    def check(kind, raw, expected, normalize):
        actual = ""
        status = "ERROR"
        error = ""
        try:
            actual = normalize()
            status = "PASS" if actual == expected else "FAIL"
        except Exception as exc:
            error = f"{type(exc).__name__}: {exc}"
            raise
        finally:
            with REPORT.open("a", encoding="utf-8", newline="") as stream:
                csv.writer(stream).writerow(
                    (request.node.nodeid, kind, raw, expected, actual, status, error)
                )
        assert actual == expected
        return actual

    return check


@pytest.fixture
def record_candidates(request):
    def record(raw, expected, actual, kind="cardinal"):
        outputs = {candidate.text for candidate in actual}
        matched = expected <= outputs if expected else not outputs
        row = {
            "test_id": request.node.nodeid,
            "kind": kind,
            "input": raw,
            "expected_candidates": sorted(expected),
            "candidates": [asdict(candidate) for candidate in actual],
            "candidate_count": len(actual),
            "expected_coverage": matched,
        }
        with CANDIDATES.open("a", encoding="utf-8") as stream:
            stream.write(json.dumps(row, ensure_ascii=False) + "\n")
    return record
