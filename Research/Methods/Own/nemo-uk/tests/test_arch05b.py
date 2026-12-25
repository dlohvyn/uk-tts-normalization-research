"""ARCH05B: graph lifetime, artifact parity and rejection. No downloads."""
import json
import hashlib
from pathlib import Path
import sys
from types import SimpleNamespace
import pytest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from cardinal_feature_graphs import FeatureGraphs
from semantic_head import SemanticHead,pack,load,save,canonical,MODEL_REV,LABELS,DIMENSION,assert_score_parity
from hybrid_runtime import ProvenanceCache
sys.path.pop(0)


def bundles():
    return [(c,g,a) for c in ("nom","gen","dat","acc","ins","loc")
            for g in ("m","f","n")
            for a in (("animate","inanimate") if c=="acc" else ("inanimate",))]


def test_graph_reuse_after_surface_eviction():
    calls=[]
    def compile(*b):
        calls.append(b)
        return SimpleNamespace(bundle=b,num_states=lambda:1)
    provider=FeatureGraphs(combinations=bundles,compile_graph=compile,
        rewrite_one=lambda s,g:s+" "+g.bundle[0])
    c=ProvenanceCache(1,provider)
    a=c.get("2")
    c.get("4")
    assert c.get("2")==a
    assert len(calls)==21 and provider.stats()["rewrites"]==63
    assert len(a["2 acc"])==6 and c.stats()["entries"]==1


def test_invalid_surface_no_compile():
    def fail(*args):
        raise AssertionError("Must not compile")
    provider=FeatureGraphs(combinations=bundles,compile_graph=fail)
    with pytest.raises(ValueError):
        provider(["001"])


@pytest.fixture
def fitted():
    np=pytest.importorskip("numpy")
    pytest.importorskip("sklearn")
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import StandardScaler
    from sklearn.linear_model import LogisticRegression
    rng=np.random.default_rng(42)
    x=rng.normal(size=(102,DIMENSION)).astype(np.float32)
    train=[{"decision":LABELS[i%len(LABELS)]} for i in range(102)]
    head=make_pipeline(StandardScaler(),LogisticRegression(
        max_iter=1000,class_weight="balanced",random_state=42))
    head.fit(x,[r["decision"] for r in train])
    a=pack(head,revision=MODEL_REV,train=train,versions={},device="cpu")
    return x,head,a


def test_json_head_parity(tmp_path,fitted):
    import numpy as np
    x,head,a=fitted
    path=tmp_path/"head.json"
    save(path,a)
    restored=load(path)
    assert list(restored.classes_)==list(head.classes_)
    assert restored.coef.dtype==head.steps[1][1].coef_.dtype
    assert restored.intercept.dtype==head.steps[1][1].intercept_.dtype
    assert_score_parity(restored.predict_log_proba(x),head.predict_log_proba(x))


def test_checksum_rejects_changes(fitted):
    _,_,a=fitted
    a["payload"]["coef"][0][0]+=1
    with pytest.raises(ValueError,match="checksum"):
        SemanticHead(a)


@pytest.mark.parametrize("key,value",[("features","wrong"),("model_revision","wrong"),("dimension",1),("scale",[0.]*DIMENSION)])
def test_incompatible_parameters(fitted,key,value):
    _,_,a=fitted
    a["payload"][key]=value
    a["sha256"]=hashlib.sha256(canonical(a["payload"])).hexdigest()
    with pytest.raises(ValueError):
        SemanticHead(a)


def test_reject_wrong_embedding_dimension(fitted):
    import numpy as np
    _,_,a=fitted
    with pytest.raises(ValueError,match="embedding"):
        SemanticHead(a).predict_log_proba(np.zeros((1,7)))


def test_float32_classifier_roundtrip(tmp_path,fitted):
    import numpy as np
    x,head,_=fitted
    clf=head.steps[1][1]
    clf.coef_=clf.coef_.astype(np.float32)
    clf.intercept_=clf.intercept_.astype(np.float32)
    train=[{"decision":LABELS[i%len(LABELS)]} for i in range(102)]
    artifact=pack(head,revision=MODEL_REV,train=train,versions={},device="cpu")
    path=tmp_path/"float32.json"
    save(path,artifact)
    restored=load(path)
    assert restored.coef.dtype==np.float32
    assert restored.intercept.dtype==np.float32
    assert_score_parity(restored.predict_log_proba(x),head.predict_log_proba(x))


def test_parity_rejects_changed_decision():
    import numpy as np
    with pytest.raises(AssertionError):
        assert_score_parity(np.array([[0.,-1e-7]]),np.array([[-1e-7,0.]]))
