"""Mechanical failure categories, independent of neural models."""
import sys
from pathlib import Path
import pytest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from audit_balanced_failures import issue_type
sys.path.pop(0)


@pytest.mark.parametrize("updates,expected",[
    ({"correct":True},None),
    ({"final_candidate_available":False},"candidate_gap"),
    ({"effective_boundary":False},"boundary_gap_with_candidate"),
    ({"selected":None},"available_without_exact_selection"),
    ({}, "available_incorrect_selection"),
    ({"action":"KEEP","preserved":True},None),
    ({"action":"KEEP","preserved":False},"preservation_failure"),
])
def test_issue_type(updates,expected):
    t={"action":"NORMALIZE","correct":False,"final_candidate_available":True,
       "effective_boundary":True,"selected":["CARDINAL",None,"text"],"preserved":False}
    t.update(updates)
    assert issue_type(t)==expected
