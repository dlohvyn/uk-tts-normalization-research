"""Traceability audit tests without models or grammar loading."""
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from audit_core_coverage import references,resolve_reference,summarize_dev,load_matrix,ROOT
sys.path.pop(0)


def test_reference_syntax():
    assert list(references("runtime:test_sentence, test_cardinal_domain; test_explicit_invalid; lexical:test_unresolved_passthrough (negative)"))==[
        ("test_runtime","test_sentence",False),("test_runtime","test_cardinal_domain",False),
        (None,"test_explicit_invalid",False),("test_lexical","test_unresolved_passthrough",True)]
    assert list(references("-"))==[]


def test_reference_status():
    cases=[{"module":"test_a","function":"test_one","status":"passed"},
           {"module":"test_b","function":"test_one","status":"passed"},
           {"module":"test_a","function":"test_two","status":"failure"}]
    assert resolve_reference(None,"test_one",False,cases)["status"]=="ambiguous"
    assert resolve_reference("test_b","test_one",True,cases)["status"]=="passed_reference"
    assert resolve_reference("test_a",None,False,cases)["status"]=="nonpassing"
    assert resolve_reference("test_c",None,False,cases)["status"]=="unmatched"


def test_matrix_inventory():
    assert len(load_matrix(ROOT/"docs/CORE-COVERAGE.csv"))==192


def test_zero_contextual_targets_not_accuracy():
    report={"split":"calibration","provisional":True,"revision":"x","dataset_hashes":{},
            "strategies":{"example":{"records":[{"targets":[{"action":"NORMALIZE","class":"CARDINAL",
            "correct":True,"candidate_available":True,"final_candidate_available":True}]}],
            "metrics":{"normalizable_span_success":{"numerator":1,"denominator":1}}}}}
    result=summarize_dev(report,"example")
    assert result["classes"]["CARDINAL"]["accuracy"]==1
    assert result["classes"]["MONEY"]["accuracy"] is None
