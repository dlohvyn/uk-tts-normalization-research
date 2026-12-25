"""Per-runtime model providers and reusable morphological evidence."""
from collections import OrderedDict
import re
from time import perf_counter

from .semantic_head import MODEL, MODEL_REV, load


class ProvenanceCache:
    """Bounded surface-level LRU with reusable feature graphs.

    No corpus prescan or precomputed gold. A miss can be expensive because
    the feature-specific graphs are compiled lazily on first use.
    Never fabricate provenance when the relation cannot be evaluated.
    """
    def __init__(self, capacity=128, builder=None):
        if type(capacity) is not int or not 1 <= capacity <= 4096:
            raise ValueError("Invalid cache capacity")
        self.capacity = capacity
        if builder is None:
            from .feature_graphs import FeatureGraphs
            builder = FeatureGraphs()
        self.builder = builder
        self.entries = OrderedDict()
        self.hits = self.misses = self.failures = 0
        self.build_seconds = 0.0

    def get(self, surface, default=None):
        if not re.fullmatch(r"[1-9][0-9]{0,11}", surface):
            return default
        if surface in self.entries:
            self.hits += 1
            self.entries.move_to_end(surface)
            return self.entries[surface]
        self.misses += 1
        start = perf_counter()
        try:
            value = self.builder([surface])[surface]
            if not value or any(not bundles for bundles in value.values()):
                raise ValueError("Incomplete provenance")
        except (ValueError, RuntimeError, KeyError):
            self.failures += 1
            return default
        finally:
            self.build_seconds += perf_counter() - start
        self.entries[surface] = value
        if len(self.entries) > self.capacity:
            self.entries.popitem(last=False)
        return value

    def stats(self):
        return {"capacity": self.capacity, "entries": len(self.entries), "hits": self.hits,
                "misses": self.misses, "failures": self.failures, "build_seconds": self.build_seconds,
                "feature_graphs": self.builder.stats() if hasattr(self.builder, "stats") else None}


class LocalProviders:
    """One experimental provider set per runtime instance, no import-time load."""
    def __init__(self, config, *, head_loader=load):
        self.config = config
        self.encoder = self.head = self.mlm = self.parser = None
        self.metadata = {}
        self.prepare_seconds = {}
        self._batcher = None
        # Validate the artifact outside the selector's abstention handler.
        # Model weights remain lazy. Missing/corrupt files fail explicitly.
        self._artifact_head = None
        if config.semantic_head_path is not None:
            started = perf_counter()
            self._artifact_head = head_loader(config.semantic_head_path)
            self.prepare_seconds["semantic_head"] = perf_counter() - started

    def _load_encoder(self):
        from .encoder import Encoder
        if self.config.shared_backbone:
            return Encoder.from_mlm(self._load_mlm(), batch_size=16, max_tokens=128)
        return Encoder(MODEL, MODEL_REV, self.config.device, 16, 128, self.config.local_files_only)

    def semantic(self, record):
        if self.head is None:
            start = perf_counter()
            head = self._artifact_head
            if head is None:
                raise ValueError("Semantic head artifact required")
            encoder = self._load_encoder()
            if encoder.revision != head.metadata["model_revision"] or encoder.model.config.hidden_size != head.metadata["dimension"]:
                raise ValueError("Encoder and saved semantic head are incompatible")
            train_count = head.metadata["training_count"]
            train_sha = head.metadata["training_sha256"]
            source = "artifact"
            self.metadata["semantic_head"] = head.metadata
            self.encoder, self.head = encoder, head
            self.metadata["encoder"] = {"model": MODEL, "revision": encoder.revision,
                "device": encoder.device, "train_count": train_count,
                "train_sha256": train_sha, "head_source": source,
                "shared_backbone": self.config.shared_backbone}
            self.prepare_seconds["semantic"] = perf_counter() - start
        if self.config.optimization_profile == "h1":
            x, _ = self.encoder.encode([record], "original")
        else:
            x, _ = self.encoder.encode([record], "original", sentence_only=True)
        return dict(zip(self.head.classes_, map(float, self.head.predict_log_proba(x["sentence_mean"])[0])))

    def _load_mlm(self):
        if self.mlm is None:
            from .mlm import LocalMLM
            t = perf_counter()
            model = LocalMLM(MODEL, revision=MODEL_REV, device=self.config.device,
                           local_files_only=self.config.local_files_only,
                           projection="full" if self.config.optimization_profile == "h1" else "masked_positions")
            self.mlm = model
            self.prepare_seconds["mlm"] = perf_counter() - t
            self.metadata["mlm"] = {"model": MODEL, "revision": model.revision, "device": model.device}
        return self.mlm

    def score(self, text, start, end):
        return self._load_mlm().score(text, start, end)

    def prefill_scores(self, selector, context, choices):
        if self.config.optimization_profile != "h2e":
            raise ValueError("Candidate packing requires h2e")
        if self._batcher is None:
            from .batching import Batcher
            self._batcher = Batcher(self._load_mlm(), enabled=True)
        self._batcher.prefill(selector, context, choices)

    def parse(self, text):
        if self.parser is None:
            from .morphology import SpacyAdapter
            t = perf_counter()
            self.parser = SpacyAdapter()
            self.prepare_seconds["parser"] = perf_counter() - t
            self.metadata["parser"] = self.parser.metadata
        return self.parser.parse(text)
