"""Pure UD and candidate-filtering tests; no external model required."""
import sys
from pathlib import Path
import pytest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from ud_morphology import UDToken,parse_feats,predict_features
from evaluate_ud_morphology import select,feature_metrics
sys.path.pop(0)


def parsed(rel="nummod",num_feats=None,noun_feats=None,upos="NUM"):
    text="Є 25 книжок."
    return text,[UDToken(1,"25",2,4,upos,num_feats or {},2,rel),
                 UDToken(2,"книжок",5,11,"NOUN",noun_feats or {},None,"root")]


def test_ud_features():
    assert parse_feats("Case=Gen|Gender=Fem")=={"Case":"Gen","Gender":"Fem"}
    assert parse_feats(None)=={}
    with pytest.raises(ValueError):
        parse_feats("Case=Nom|Case=Gen")


def test_government_not_agreement():
    text,tokens=parsed("nummod:gov",{"Case":"Nom"},{"Case":"Gen","Gender":"Fem"})
    result=predict_features(text,2,4,tokens)
    assert result["features"]=={"case":"nom","gender":"f","animacy":None}


def test_government_unknown_case():
    text,tokens=parsed("nummod:gov",{},{"Case":"Gen","Gender":"Fem"})
    assert predict_features(text,2,4,tokens)["features"]["case"] is None


def test_agreement_and_direct_ablation():
    text,tokens=parsed("nummod",{},{"Case":"Ins","Gender":"Fem","Animacy":"Inan"})
    assert predict_features(text,2,4,tokens)["features"]=={"case":"ins","gender":"f","animacy":"inanimate"}
    assert all(v is None for v in predict_features(text,2,4,tokens,strategy="direct")["features"].values())


def test_conflicting_case_abstains():
    text,tokens=parsed("nummod",{"Case":"Nom"},{"Case":"Gen"})
    r=predict_features(text,2,4,tokens)
    assert r["features"]["case"] is None and r["sources"]["case"]=="conflict"


def test_multivalued_unknown():
    text,tokens=parsed("nummod",{"Case":"Nom,Acc"},{})
    assert predict_features(text,2,4,tokens)["features"]["case"] is None


def test_wrong_pos_and_unaligned():
    text,tokens=parsed(upos="X")
    assert predict_features(text,2,4,tokens)["status"]=="not_num"
    assert predict_features(text,2,4,[])["status"]=="unaligned"


def test_no_adjacent_noun_guess():
    text,tokens=parsed("dep",{},{"Case":"Gen","Gender":"Fem"})
    assert all(v is None for v in predict_features(text,2,4,tokens)["features"].values())


def sample():
    candidates=[{"text":"два","scores":{"pll":-1,"tokens":3}},
                {"text":"двома","scores":{"pll":-2,"tokens":4}}]
    provenance={"два":[{"case":"nom","gender":"m","animacy":None},
                       {"case":"acc","gender":"m","animacy":"inanimate"}],
                "двома":[{"case":"ins","gender":"m","animacy":None}]}
    return candidates,provenance


def test_unknown_replays_pll():
    c,p=sample()
    r=select(c,p,{"case":None,"gender":None,"animacy":None},"predicted_features")
    assert r["selected"]=="два" and r["potential_masked_rows"]==7


def test_singleton_bypass():
    c,p=sample()
    r=select(c,p,{"case":"ins","gender":None,"animacy":"animate"},"predicted_features")
    assert r["selected"]=="двома" and r["potential_masked_rows"]==0


def test_empty_filter_abstention():
    c,p=sample()
    r=select(c,p,{"case":"loc","gender":None,"animacy":None},"predicted_case")
    assert r["selected"] is None and r["reason"]=="empty_filter"


def test_feature_metrics_missing():
    r={"gold_features":{"case":"nom","gender":None,"animacy":"inanimate"},
       "prediction":{"features":{"case":None,"gender":"m","animacy":"animate"}}}
    m=feature_metrics([r])
    assert m["case"]["overall_success"]["value"]==0
    assert m["case"]["accuracy_when_predicted"]["value"] is None
    assert m["gender"]["coverage"]["denominator"]==0
    assert m["animacy"]["coverage"]["denominator"]==0
