"""Development fixture review and evidence strata; no model dependency."""
from collections import Counter
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from generate_context_dev_v02 import generate, review_rows
from generate_context_dev import generate as generate_v1
from analyze_context_v02 import evidence_metrics
sys.path.pop(0)


def test_fixture_counts():
    rows=generate()
    assert Counter(r["split"] for r in rows)=={"train":102,"calibration":54,"validation":54}
    assert len(review_rows(rows))==88


def test_provisional_evidence():
    rows=generate()
    assert all(r["review_status"]=="provisional" for r in rows)
    assert all((r["decision"]=="KEEP")==(r["evidence"]=="underdetermined") for r in rows)
    assert all(r["evidence"]=="explicit" for r in rows if r["decision"].startswith("DURATION/"))


def test_no_v01_surface_or_text_overlap():
    old=generate_v1()
    new=generate()
    for key in ("surface","text"):
        assert not ({r[key] for r in old}&{r[key] for r in new})


def test_review_family_counts():
    rows=generate()
    review=review_rows(rows)
    assert sum(len(r["surfaces"]) for r in review)==len(rows)
    assert all(r["template"].count("{s}")==1 for r in review)


def test_evidence_metric():
    row=next(r for r in generate() if r["evidence"]=="underdetermined")
    predictions=[{"id":row["id"],"gold":"KEEP","prediction":"KEEP","permitted":["KEEP"]}]
    result=evidence_metrics(predictions,{row["id"]:row})
    assert result["underdetermined"]["metrics"]["preservation"]["value"]==1
    assert result["underdetermined"]["groups"]["families"]["all_correct"]==1
