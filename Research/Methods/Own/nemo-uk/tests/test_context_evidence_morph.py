"""No model downloads or grammar construction for these unit tests."""
import sys
from pathlib import Path
from types import SimpleNamespace
import json
import pytest

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"scripts"))
from context_evidence import evidence_decision
from rank_cardinal_morph import validate_records, rank_record, summarize
from mlm_resolver import aggregate_scores
sys.path.pop(0)


def record(text):
    a=text.index("2:30")
    return {"text":text,"shape":"colon","surface":"2:30","start":a,"end":a+4}


@pytest.mark.parametrize("text,expected",[
    ("Тривалість 2:30 записано в годинах і хвилинах.","DURATION/HM"),
    ("Тривалість 2:30 подано у хвилинах та секундах.","DURATION/MS"),
    ("Тривалість 2:30 записано без одиниць.","KEEP"),
    ("Тривалість 2:30 записано у годинах і хвилинах або хвилинах і секундах.",None),
    ("Час: 2:30.",None),
    ("У звіті 2:30 перше число означає години, друге — хвилини.","DURATION/HM"),
])
def test_evidence(text,expected):
    assert evidence_decision(record(text),("TIME","DURATION/HM","DURATION/MS","KEEP"))[0]==expected


def test_defer_and_unavailable():
    assert evidence_decision(record("Сеанс тривав 2:30."),("TIME","KEEP"),defer_duration=True)[0]=="KEEP"
    assert evidence_decision(record("Тривалість 2:30 подано в годинах і хвилинах."),("TIME","KEEP"))[0]=="KEEP"


def test_fixture():
    rows=validate_records([json.loads(l) for l in (ROOT/"data/cardinal-morph-dev.jsonl").read_text().splitlines()])
    assert len(rows)==26 and {r["features"]["case"] for r in rows}=={"nom","gen","dat","acc","ins","loc"}


def test_ranker_does_not_use_gold():
    r={"id":"r","text":"Є 2 книжки.","surface":"2","start":2,"end":3,
       "accepted":["дві"],"features":{"case":"nom"}}
    class Fake:
        def score(self,text,a,b):
            return aggregate_scores([-1 if text[a:b]=="дві" else -3],[0])
    c=[SimpleNamespace(text="два",cost=0),SimpleNamespace(text="дві",cost=1)]
    result=rank_record(r,c,Fake())
    assert result["selected"]["wfst"]=="два"
    assert result["selected"]["pll"]=="дві"
    assert rank_record({**r,"accepted":["два"]},c,Fake())["selected"]==result["selected"]
    assert summarize([result])["candidate_recall"]["value"]==1
    assert summarize([result])["modes"]["pll"]["span_success"]["value"]==1


def test_scoring_error_abstains():
    r={"id":"r","text":"2","surface":"2","start":0,"end":1,
       "accepted":["дві"],"features":{"case":"nom"}}
    class Fake:
        def score(self,*args):
            raise ValueError("budget")
    result=rank_record(r,[SimpleNamespace(text="дві",cost=0)],Fake())
    assert result["candidate_recall"] and result["selected"]["wfst"]=="дві"
    assert result["selected"]["pll"] is None


@pytest.mark.parametrize("verb", ["тривав", "тривала", "тривало", "тривали", "триває", "тривають", "триватиме"])
def test_duration_verb_forms(verb):
    assert evidence_decision(record(f"Сеанс {verb} 2:30."),
        ("TIME","DURATION/HM","DURATION/MS","KEEP"), defer_duration=True)[0] == "KEEP"


def test_duration_stem_boundary():
    assert evidence_decision(record("На табло тривога: 2:30."),
        ("TIME","KEEP"), defer_duration=True)[0] is None
