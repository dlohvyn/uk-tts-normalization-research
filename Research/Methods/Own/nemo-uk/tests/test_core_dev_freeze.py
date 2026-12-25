"""M05D candidate integrity and validation gate, no model inference."""
import sys
from pathlib import Path
import json
import pytest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from freeze_core_dev import FILES,REVIEW,verify_manifest,ROOT,NAMES
from validate_protection_dev import read,expected_outputs
sys.path.pop(0)


def test_versioned_inventory_and_ledger():
    old={r["id"]:r for n in NAMES for r in read(ROOT/"data"/(n+"-v01.jsonl"))}
    new={r["id"]:r for p in FILES for r in read(p)}
    ledger=json.loads(REVIEW.read_text(encoding="utf-8"))
    assert len(old)==len(new)==400 and old.keys()==new.keys()
    assert {k for k in old if old[k]!=new[k]}=={x["id"] for x in ledger["changes"]}
    assert len(ledger["changes"])==12
    for k,r in new.items():
        assert r["text"]==old[k]["text"] and r["split"]==old[k]["split"]
        assert expected_outputs(r)==set(r["accepted_outputs"])
        assert r["review_status"]=="provisional"


def test_dual_dot_reconstruction():
    rows=read(FILES[1])
    row=next(r for r in rows if r["id"]=="prot-v01-val-invalid_minor_currency-control")
    t=row["targets"][0]
    assert t["surface"].endswith(".") and t["preserve_terminal_dot"]
    assert all(s.endswith(".") and not s.endswith("..") for s in expected_outputs(row))
    t["accepted"][0]["text"]+="."
    with pytest.raises(ValueError,match="dual-use"):
        expected_outputs(row)


@pytest.mark.parametrize("manifest",[{},{"schema":"core-dev-v02-freeze-1","status":"review_candidate"}])
def test_unapproved_manifest_rejected_before_runtime(manifest):
    with pytest.raises(ValueError,match="authorized"):
        verify_manifest(manifest,Path("unused"),"auto")
