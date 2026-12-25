"""Versioned, non-executable semantic head artifact (JSON, no pickle).

The model is a StandardScaler + multinomial LogisticRegression fitted
on original sentence-mean XLM-RoBERTa hidden states.
"""
import hashlib
import json
from pathlib import Path
import re
from tempfile import NamedTemporaryFile
import os

MODEL="ukr-models/xlm-roberta-base-uk"
MODEL_REV="e68ebff4c43f1a9db1027f728508a984b34dd224"
SCHEMA="uk-tn-semantic-head-v2"
FEATURES="original-marked-span/last-hidden-state/sentence-mean/v1"
LABELS=("CARDINAL","DATE","DIGIT","DURATION/HM","DURATION/MS","FRACTION","KEEP","TIME")
DIMENSION=768
MAX_BYTES=2*1024*1024


def training_digest(rows):
    return hashlib.sha256(json.dumps(rows,ensure_ascii=False,sort_keys=True).encode()).hexdigest()


def canonical(data):
    return json.dumps(data,ensure_ascii=False,sort_keys=True,separators=(",",":"),
                      allow_nan=False).encode("utf-8")


class SemanticHead:
    def __init__(self, artifact, *, expected_revision=MODEL_REV):
        import numpy as np
        data=artifact["payload"]
        if artifact["sha256"]!=hashlib.sha256(canonical(data)).hexdigest():
            raise ValueError("Semantic head checksum mismatch")
        if (data["schema"]!=SCHEMA or data["model"]!=MODEL or
            data["model_revision"]!=expected_revision or data["features"]!=FEATURES or
            data["dimension"]!=DIMENSION or tuple(data["classes"])!=LABELS or
            data["training_count"]!=102 or not re.fullmatch(r"[0-9a-f]{64}",data["training_sha256"])):
            raise ValueError("Incompatible semantic head metadata")
        self.classes_=np.asarray(LABELS)
        self.mean=np.asarray(data["mean"],dtype=np.float64)
        self.scale=np.asarray(data["scale"],dtype=np.float64)
        if data.get("coef_dtype") not in ("float32","float64") or data.get("intercept_dtype") not in ("float32","float64"):
            raise ValueError("Unsupported classifier parameter dtype")
        self.coef=np.asarray(data["coef"],dtype=data["coef_dtype"])
        self.intercept=np.asarray(data["intercept"],dtype=data["intercept_dtype"])
        if (self.mean.shape!=(DIMENSION,) or self.scale.shape!=(DIMENSION,) or
            self.coef.shape!=(len(LABELS),DIMENSION) or self.intercept.shape!=(len(LABELS),)):
            raise ValueError("Incompatible semantic head array dimensions")
        if (not all(np.isfinite(a).all() for a in (self.mean,self.scale,self.coef,self.intercept))
                or not (self.scale>0).all()):
            raise ValueError("Invalid semantic head parameters")
        self.metadata={k:data[k] for k in ("schema","model","model_revision","features","dimension",
            "training_sha256","training_count","versions","training_device","coef_dtype","intercept_dtype")}
        self.metadata["sha256"]=artifact["sha256"]

    def predict_log_proba(self, x):
        import numpy as np
        x=np.asarray(x)
        if x.ndim!=2 or x.shape[1]!=DIMENSION or not np.isfinite(x).all():
            raise ValueError("Invalid semantic embedding")
        # sklearn StandardScaler preserves float32 input, including
        # separate rounded subtraction and division. Match that behavior.
        z=x.copy() if x.dtype in (np.float32,np.float64) else x.astype(np.float64)
        z-=self.mean.astype(z.dtype)
        z/=self.scale.astype(z.dtype)
        logits=z @ self.coef.T + self.intercept
        shifted=logits-logits.max(axis=1,keepdims=True)
        result=shifted-np.log(np.exp(shifted).sum(axis=1,keepdims=True))
        if not np.isfinite(result).all():
            raise ValueError("Nonfinite semantic scores")
        return result


def pack(pipeline, *, revision, train, versions, device):
    scaler, classifier=(step[1] for step in pipeline.steps)
    data={"schema":SCHEMA,"model":MODEL,"model_revision":revision,
          "features":FEATURES,"dimension":DIMENSION,
          "classes":classifier.classes_.tolist(),
          "training_count":len(train),"training_sha256":training_digest(train),
          "versions":versions,"training_device":device,
          "mean":scaler.mean_.tolist(),"scale":scaler.scale_.tolist(),
          "coef_dtype":str(classifier.coef_.dtype),"intercept_dtype":str(classifier.intercept_.dtype),
          "coef":classifier.coef_.tolist(),"intercept":classifier.intercept_.tolist()}
    artifact={"payload":data,"sha256":hashlib.sha256(canonical(data)).hexdigest()}
    SemanticHead(artifact)
    return artifact


# Allow small floating-point differences across BLAS and log-softmax
# implementations, while explicitly requiring identical class decisions.
SCORE_ATOL=2e-5
SCORE_RTOL=2e-6


def assert_score_parity(actual, expected):
    import numpy as np
    np.testing.assert_allclose(actual,expected,rtol=SCORE_RTOL,atol=SCORE_ATOL)
    np.testing.assert_array_equal(actual.argmax(axis=1),expected.argmax(axis=1))


def load(path):
    path=Path(path)
    with path.open("rb") as f:
        raw=f.read(MAX_BYTES+1)
    if len(raw)>MAX_BYTES:
        raise ValueError("Semantic head artifact too large")
    try:
        return SemanticHead(json.loads(raw))
    except (KeyError,TypeError,OverflowError) as exc:
        raise ValueError("Malformed semantic head") from exc


def save(path, artifact):
    SemanticHead(artifact)
    path=Path(path)
    path.parent.mkdir(parents=True,exist_ok=True)
    temp=None
    try:
        with NamedTemporaryFile(dir=path.parent,suffix=".json",delete=False) as f:
            temp=Path(f.name)
            f.write(canonical(artifact)+b"\n")
        os.replace(temp,path)
    finally:
        if temp is not None:
            temp.unlink(missing_ok=True)
