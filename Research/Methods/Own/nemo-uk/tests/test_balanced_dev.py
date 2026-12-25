"""Balanced dataset contracts and class reporting."""
import sys
from pathlib import Path
import pytest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from validate_balanced_dev import audit,DATA,read
from evaluate_core_dev import summarize_classes
sys.path.pop(0)


def test_balanced_inventory():
    report=audit(read(DATA),[])
    assert report["records"]==208 and report["families"]==104
    assert report["actions"]=={"NORMALIZE":182,"KEEP":26}
    assert len(report["classes"])==13


def test_exact_exposure_fails():
    rows=read(DATA)
    with pytest.raises(ValueError,match="exposure"):
        audit(rows,[rows[0]])


def test_lock_contract():
    rows=read(DATA)
    row=next(r for r in rows if r.get("protection_input"))
    row["protection_input"]=[]
    with pytest.raises(ValueError,match="lock"):
        audit(rows,[])


def test_family_split_rejected():
    rows=read(DATA)
    rows[0]["split"]="validation"
    with pytest.raises(ValueError,match="family|Quota"):
        audit(rows,[])


def test_empty_class_not_zero_accuracy():
    result=summarize_classes([])
    assert len(result)==13
    assert result["ORDINAL"]["normalizable_span_success"]=={"numerator":0,"denominator":0,"value":None}
