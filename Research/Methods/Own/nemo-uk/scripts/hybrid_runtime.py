"""ARCH-05A: reusable experimental normalization facade.

Only runtime orchestration; original WFST graphs and selector policies
remain unchanged. Local providers are initialized lazily. No oracle
annotations or evaluation corpus needed to normalize a new sentence.
"""
from collections import OrderedDict
from dataclasses import dataclass
import hashlib
import json
import math
import re
from time import perf_counter

from hybrid_selector import HybridSelector
from nemo_text_processing.text_normalization.uk.contextual_selection import (
    normalize_contextual, select_analysis,
)
from nemo_text_processing.text_normalization.uk.class_routed import normalize_routed

MODES = ("deterministic_routed", "rules", "hybrid_pll", "hybrid_spacy_pll")
MODEL = "ukr-models/xlm-roberta-base-uk"
MODEL_REV = "e68ebff4c43f1a9db1027f728508a984b34dd224"


@dataclass(frozen=True)
class RuntimeConfig:
    mode: str = "rules"
    cache_dir: str | None = None
    device: str = "auto"
    local_files_only: bool = True
    semantic_margin: float = 0.0
    pll_margin: float = 0.0
    provenance_cache_size: int = 128
    semantic_head_path: str | None = None
    shared_backbone: bool = False

    def __post_init__(self):
        if self.mode not in MODES or self.device not in ("auto","cpu","mps","cuda"):
            raise ValueError("Unsupported runtime mode or device")
        if any(not math.isfinite(v) or v < 0 for v in (self.semantic_margin,self.pll_margin)):
            raise ValueError("Margins must be finite and nonnegative")
        if type(self.provenance_cache_size) is not int or not 1 <= self.provenance_cache_size <= 4096:
            raise ValueError("provenance_cache_size must be 1..4096")


class ProvenanceCache:
    """Bounded surface-level LRU with reusable feature graphs.

    No corpus prescan or precomputed gold. A miss can be expensive because
    the feature-specific graphs are compiled lazily on first use.
    Never fabricate provenance when the relation cannot be evaluated.
    """
    def __init__(self, capacity=128, builder=None):
        if type(capacity) is not int or not 1 <= capacity <= 4096:
            raise ValueError("Invalid cache capacity")
        self.capacity=capacity
        if builder is None:
            from cardinal_feature_graphs import FeatureGraphs
            builder=FeatureGraphs()
        self.builder=builder
        self.entries=OrderedDict()
        self.hits=self.misses=self.failures=0
        self.build_seconds=0.0

    def get(self, surface, default=None):
        if not re.fullmatch(r"[1-9][0-9]{0,11}", surface):
            return default
        if surface in self.entries:
            self.hits+=1
            self.entries.move_to_end(surface)
            return self.entries[surface]
        self.misses+=1
        start=perf_counter()
        try:
            value=self.builder([surface])[surface]
            if not value or any(not bundles for bundles in value.values()):
                raise ValueError("Incomplete provenance")
        except (ValueError,RuntimeError,KeyError):
            self.failures+=1
            return default
        finally:
            self.build_seconds+=perf_counter()-start
        self.entries[surface]=value
        if len(self.entries)>self.capacity:
            self.entries.popitem(last=False)
        return value

    def stats(self):
        return {"capacity":self.capacity,"entries":len(self.entries),"hits":self.hits,
                "misses":self.misses,"failures":self.failures,"build_seconds":self.build_seconds,
                "feature_graphs":self.builder.stats() if hasattr(self.builder,"stats") else None}


class LocalProviders:
    """One experimental provider set per runtime instance, no import-time load."""
    def __init__(self, config):
        self.config=config
        self.encoder=self.head=self.mlm=self.parser=None
        self.metadata={}
        self.prepare_seconds={}

    def _load_encoder(self):
        from context_encoder import Encoder
        if self.config.shared_backbone:
            return Encoder.from_mlm(self._load_mlm(), batch_size=16, max_tokens=128)
        return Encoder(MODEL,MODEL_REV,self.config.device,16,128,self.config.local_files_only)

    def semantic(self, record):
        if self.head is None:
            start=perf_counter()
            if self.config.semantic_head_path is not None:
                from semantic_head import load
                head=load(self.config.semantic_head_path)
                encoder=self._load_encoder()
                if encoder.revision!=head.metadata["model_revision"] or encoder.model.config.hidden_size!=head.metadata["dimension"]:
                    raise ValueError("Encoder and saved semantic head are incompatible")
                train_count=head.metadata["training_count"]
                train_sha=head.metadata["training_sha256"]
                source="artifact"
                self.metadata["semantic_head"]=head.metadata
            else:
                # Compatibility path for old experiments; explicit artifact
                # use never silently falls back to training.
                from generate_context_dev_v02 import generate
                from sklearn.pipeline import make_pipeline
                from sklearn.preprocessing import StandardScaler
                from sklearn.linear_model import LogisticRegression
                train=[r for r in generate() if r["split"]=="train"]
                encoder=self._load_encoder()
                x,_=encoder.encode(train,"original")
                head=make_pipeline(StandardScaler(),LogisticRegression(
                    max_iter=1000,class_weight="balanced",random_state=42))
                head.fit(x["sentence_mean"],[r["decision"] for r in train])
                train_count=len(train)
                train_sha=hashlib.sha256(json.dumps(train,ensure_ascii=False,sort_keys=True).encode()).hexdigest()
                source="legacy_train"
            self.encoder,self.head=encoder,head
            self.metadata["encoder"]={"model":MODEL,"revision":encoder.revision,
                "device":encoder.device,"train_count":train_count,
                "train_sha256":train_sha,"head_source":source,
                "shared_backbone":self.config.shared_backbone}
            self.prepare_seconds["semantic"]=perf_counter()-start
        x,_=self.encoder.encode([record],"original")
        return dict(zip(self.head.classes_,map(float,self.head.predict_log_proba(x["sentence_mean"])[0])))

    def _load_mlm(self):
        if self.mlm is None:
            from mlm_resolver import LocalMLM
            t=perf_counter()
            model=LocalMLM(MODEL,revision=MODEL_REV,device=self.config.device,
                           local_files_only=self.config.local_files_only)
            self.mlm=model
            self.prepare_seconds["mlm"]=perf_counter()-t
            self.metadata["mlm"]={"model":MODEL,"revision":model.revision,"device":model.device}
        return self.mlm

    def score(self, text, start, end):
        return self._load_mlm().score(text,start,end)

    def parse(self,text):
        if self.parser is None:
            from ud_morphology import SpacyAdapter
            t=perf_counter()
            self.parser=SpacyAdapter()
            self.prepare_seconds["parser"]=perf_counter()-t
            self.metadata["parser"]=self.parser.metadata
        return self.parser.parse(text)


@dataclass(frozen=True)
class RuntimeResult:
    text: str
    mode: str
    decisions: tuple | None
    trace: tuple
    seconds: float


class HybridRuntime:
    """Sequential, single-instance API. Not thread safe; no batch joint search."""
    def __init__(self, config=None, *, providers=None, provenance=None):
        self.config=RuntimeConfig() if config is None else config
        self.providers=LocalProviders(self.config) if providers is None else providers
        self.provenance=ProvenanceCache(self.config.provenance_cache_size) if provenance is None else provenance

    def normalize(self,text,*,format_locale=None):
        if not isinstance(text,str) or len(text)>4096:
            raise ValueError("Expected presegmented text of at most 4096 characters")
        started=perf_counter()
        options={"profile":"strict","cache_dir":self.config.cache_dir,"format_locale":format_locale}
        if self.config.mode=="deterministic_routed":
            output=normalize_routed(text,**options)
            return RuntimeResult(output,self.config.mode,None,(),perf_counter()-started)
        analysis,base=normalize_contextual(text,max_candidates=32,**options)
        if self.config.mode=="rules":
            return RuntimeResult(base.text,self.config.mode,base.decisions,(),perf_counter()-started)
        selector=HybridSelector(semantic=self.providers.semantic,score=self.providers.score,
            parser=self.providers,provenance=self.provenance,use_morphology=self.config.mode=="hybrid_spacy_pll",
            semantic_margin=self.config.semantic_margin,pll_margin=self.config.pll_margin,cache={})
        result=select_analysis(analysis,selector)
        return RuntimeResult(result.text,self.config.mode,result.decisions,tuple(selector.trace),perf_counter()-started)
