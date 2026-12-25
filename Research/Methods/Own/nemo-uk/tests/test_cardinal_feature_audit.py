"""Pure filtering tests; no model downloads or WFST construction."""
import sys
from pathlib import Path
import pytest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from audit_cardinal_features import compatible, filter_record, summarize, validate_archive
sys.path.pop(0)


def bundle(case,gender="m",animacy=None):
    return {"case":case,"gender":gender,"animacy":animacy}


def test_nonacc_animacy_irrelevant():
    assert compatible(bundle("dat","f"),{"case":"dat","gender":"f","animacy":"animate"},"oracle_features")


def test_accusative_animacy_constraint():
    gold={"case":"acc","gender":"m","animacy":"animate"}
    assert not compatible(bundle("acc","m","inanimate"),gold,"oracle_features")
    assert compatible(bundle("acc","m","inanimate"),gold,"oracle_case")
    assert compatible(bundle("acc","m","animate"),gold,"oracle_features")


def sample():
    record={"id":"r","features":{"case":"ins","gender":None,"animacy":"animate"},
            "accepted":["двома"]}
    candidates=[{"text":"два","cost":0,"scores":{"pll":-1,"mean_pll":-1,"span_mean_pll":-1,"tokens":3}},
                {"text":"двома","cost":1,"scores":{"pll":-2,"mean_pll":-2,"span_mean_pll":-2,"tokens":4}}]
    provenance={"два":[bundle("nom"),bundle("acc","m","inanimate")],
                "двома":[bundle("ins"),bundle("ins","f")]}
    return record,{"candidates":candidates},provenance


def test_filter_reuses_scores_and_keeps_syncretism():
    r,a,p=sample()
    base=filter_record(r,a,p,"unfiltered")
    filtered=filter_record(r,a,p,"oracle_features")
    assert base["selected"]["pll"]=="два"
    assert filtered["selected"]["pll"]==filtered["selected"]["unique"]=="двома"
    assert filtered["potential_masked_rows"]==0
    assert summarize([filtered])["modes"]["unique"]["span_success"]["value"]==1


def test_feature_filter_does_not_use_gold_reading():
    r,a,p=sample()
    x=filter_record(r,a,p,"oracle_case")
    y=filter_record({**r,"accepted":["два"]},a,p,"oracle_case")
    assert x["selected"]==y["selected"]
    assert x["candidate_recall"] and not y["candidate_recall"]


def test_missing_provenance_fails_closed():
    r,a,p=sample()
    del p["два"]
    with pytest.raises(ValueError,match="relation mismatch"):
        filter_record(r,a,p,"oracle_features")


def test_empty_filter_abstains():
    r,a,p=sample()
    result=filter_record({**r,"features":{"case":"loc","gender":None}},a,p,"oracle_case")
    assert result["retained_count"]==0 and all(v is None for v in result["selected"].values())


def test_incompatible_archive():
    with pytest.raises(ValueError,match="Incompatible"):
        validate_archive({"scope":"ORACLE_CARDINAL_PROVISIONAL_DEV","dataset_sha256":"old",
                          "grammar_fingerprint":"g"},[],"new","g")
