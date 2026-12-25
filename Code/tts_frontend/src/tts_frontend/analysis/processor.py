"""Stage 02 orchestration over the shared TextDocument contract."""

from bisect import bisect_right
from dataclasses import asdict, replace
from typing import Any

from ..core import TextDocument
from ..core.languages import language_tag
from ..core.offsets import identity_mapping, link_normalization_mapping, validate_offset_mapping
from .config import AnalysisConfig
from .contracts import (
    Annotation,
    LanguageDetector,
    LanguageResolver,
    ProtectedRange,
    SentenceSegmenter,
)
from .language import (
    ContextLanguageResolver,
    dominant,
    tokenize,
)
from .routing import LanguageRoutes
from .segmentation import protected_ranges, structure, validate_sentences


class TextAnalyzer:
    """Attach sentence-level analysis and preserve the Stage 01 provenance chain."""

    def __init__(
        self,
        config: AnalysisConfig | None = None,
        *,
        segmenter: SentenceSegmenter,
        detector: LanguageDetector | None = None,
        resolver: LanguageResolver | None = None,
    ):
        if (detector is None) == (resolver is None):
            raise ValueError("Supply exactly one language detector or language resolver.")
        self.config = config if config is not None else AnalysisConfig()
        self.segmenter = segmenter
        self.detector = detector
        self.resolver = (
            resolver if resolver is not None else ContextLanguageResolver(detector, self.config)
        )

    def process(self, document: TextDocument) -> TextDocument:
        source, raw_mapping, supplied_annotations = _analysis_input(document)
        annotations, warnings = _annotations(supplied_annotations, document.text, source)
        working, blocks, boundaries = structure(
            document.text, self.config.line_break_policy, annotations
        )
        if working != document.text:
            for item in annotations:
                for key in ("text", "surface"):
                    if key in item:
                        item[key] = working[item["start"] : item["end"]]
        protected_annotations = [a for a in annotations if a["kind"] == "protected"]
        block_starts = [start for start, _, _ in blocks]
        protected_by_block: dict[int, list[Annotation]] = {}
        for item in protected_annotations:
            index = bisect_right(block_starts, item["start"]) - 1
            if index < 0 or item["end"] > blocks[index][1]:
                raise ValueError("A protected annotation crosses a structural block boundary.")
            protected_by_block.setdefault(index, []).append(item)

        language_hints = [a for a in annotations if a["kind"] == "language"]
        context = language_tag(document.language) if document.language is not None else None
        default = context or language_tag(self.config.default_context_language)
        routes = LanguageRoutes(self.config)
        result_blocks, result_sentences, result_tokens = [], [], []
        result_languages, result_protected = [], []
        for block_id, (start, end, kind) in enumerate(blocks):
            block = (start, end)
            ranges = protected_ranges(working, block, protected_by_block.get(block_id, []))
            abbreviations = getattr(self.segmenter, "abbreviations", None)
            if abbreviations is not None:
                ranges.extend(abbreviations(working, block))
            ranges.sort(key=lambda item: (item.start, item.end, item.kind))
            sentences = self.segmenter.segment(working, block, ranges)
            validate_sentences(working, block, sentences, ranges)
            sentence_ids = []
            first_token = len(result_tokens)
            first_range = 0
            for sentence in sentences:
                sentence_id = len(result_sentences)
                sentence_ids.append(sentence_id)
                left, right = sentence
                tokens = tokenize(working, sentence)
                while first_range < len(ranges) and ranges[first_range].end <= left:
                    first_range += 1
                sentence_ranges: list[ProtectedRange] = []
                for index in range(first_range, len(ranges)):
                    item = ranges[index]
                    if item.start >= right:
                        break
                    if left <= item.start and item.end <= right:
                        sentence_ranges.append(item)
                resolved, sentence_evidence = self.resolver.resolve(
                    working, sentence, tokens, language_hints, sentence_ranges, context
                )
                sentence_context = sentence_evidence.language
                if sentence_context in {"und", "zxx"}:
                    sentence_context = default
                token_start = len(result_tokens)
                span_start = len(result_languages)
                for token, (evidence, token_context) in zip(tokens, resolved, strict=True):
                    recommendation = (
                        evidence.language
                        if evidence.language not in {"und", "zxx"}
                        else token_context
                        if token_context != "und"
                        else sentence_context
                    )
                    record = {
                        "sentence_id": sentence_id,
                        "detected_language": evidence.language,
                        "context_language": token_context,
                        "script": token.script,
                        "confidence": evidence.confidence,
                        "source": evidence.source,
                        "normalization_language": recommendation
                        if recommendation != "und"
                        else None,
                        "normalization_source": (
                            evidence.source
                            if evidence.language not in {"und", "zxx"}
                            else "context"
                            if token_context != "und"
                            else "sentence_fallback"
                        ),
                        "pronunciation_language": (
                            evidence.language if evidence.language not in {"und", "zxx"} else None
                        ),
                    }
                    result_tokens.append({**asdict(token), **record})
                    previous = result_languages[-1] if len(result_languages) > span_start else None
                    if not _extend_span(working, previous, token.start, token.end, record):
                        result_languages.append({**record, "start": token.start, "end": token.end})
                for span in result_languages[span_start:]:
                    span["processing_hints"] = routes.hints(
                        span["normalization_language"], span["pronunciation_language"]
                    )
                protected_start = len(result_protected)
                token_ends = [token.end for token in tokens]
                for item in sentence_ranges:
                    contexts = set()
                    for index in range(bisect_right(token_ends, item.start), len(tokens)):
                        if tokens[index].start >= item.end:
                            break
                        if resolved[index][1] != "und":
                            contexts.add(resolved[index][1])
                    language = (
                        next(iter(contexts))
                        if len(contexts) == 1
                        else ("und" if len(contexts) > 1 else sentence_context)
                    )
                    result_protected.append(
                        {
                            **asdict(item),
                            "sentence_id": sentence_id,
                            "context_language": language,
                            "context_source": (
                                "local"
                                if len(contexts) == 1
                                else "conflict"
                                if contexts
                                else _context_source(sentence_evidence.language, context)
                            ),
                            "normalization_language": language if language != "und" else None,
                            "processing_hints": routes.hints(language, None),
                        }
                    )
                labels = [t["detected_language"] for t in result_tokens[token_start:]]
                result_sentences.append(
                    {
                        "id": sentence_id,
                        "block_id": block_id,
                        "start": left,
                        "end": right,
                        "primary_language": sentence_evidence.language,
                        "context_language": sentence_context,
                        "language_source": sentence_evidence.source,
                        "context_source": _context_source(sentence_evidence.language, context),
                        "languages": _languages(labels),
                        "token_range": [token_start, len(result_tokens)],
                        "language_span_range": [span_start, len(result_languages)],
                        "protected_range": [protected_start, len(result_protected)],
                        "processing_hints": routes.hints(sentence_context, sentence_context),
                    }
                )
            labels = [t["detected_language"] for t in result_tokens[first_token:]]
            block_language = dominant(labels)
            result_blocks.append(
                {
                    "id": block_id,
                    "start": start,
                    "end": end,
                    "kind": kind,
                    "sentence_ids": sentence_ids,
                    "primary_language": block_language,
                    "context_language": default
                    if block_language in {"und", "zxx"}
                    else block_language,
                    "languages": _languages(labels),
                }
            )

        if any(t["kind"] == "WORD" and t["detected_language"] == "und" for t in result_tokens):
            warnings.append({"code": "LANGUAGE_UNDETERMINED"})
        warnings.extend(
            {
                "code": "CAPABILITY_UNAVAILABLE",
                "stage": stage,
                "language": language,
                "fallback": action,
            }
            for language, stage, action in sorted(routes.missing)
        )
        labels = [t["detected_language"] for t in result_tokens]
        metadata = {
            "schema_version": 1,
            "input_text": document.text,
            "input_coordinate_system": source,
            "analyzed_text": working,
            "segmenter": self.segmenter.method,
            "language_detector": self.detector.method if self.detector is not None else None,
            "language_resolver": getattr(self.resolver, "method", type(self.resolver).__name__),
            "lid_status": "no_error",
            "primary_language": dominant(labels),
            "languages": _languages(labels),
            "blocks": result_blocks,
            "sentences": result_sentences,
            "tokens": result_tokens,
            "language_spans": result_languages,
            "protected_ranges": result_protected,
            "annotations": annotations,
            "boundaries": [{"start": a, "end": b, "kind": kind} for a, b, kind in boundaries],
            "offset_mapping": {
                source: identity_mapping(working, source),
                "original_text": raw_mapping,
            },
            "transformations": [
                {
                    "rule_id": "soft_wrap_to_space",
                    "source_range": [a, b],
                    "input_fragment": document.text[a:b],
                    "output_fragment": working[a:b],
                }
                for a, b, kind in boundaries
                if kind == "soft_wrap"
            ],
            "warnings": warnings,
        }
        document_metadata = {**document.metadata, "text_analysis": metadata}
        if working != document.text and "annotation_input" in document_metadata:
            document_metadata.pop("annotations", None)
        return replace(document, text=working, metadata=document_metadata)


def _extend_span(
    text: str, previous: dict[str, Any] | None, start: int, end: int, record: dict[str, Any]
) -> bool:
    if previous is None or text[previous["end"] : start].strip():
        return False
    if (previous["source"] == "explicit") != (record["source"] == "explicit"):
        return False
    if any(
        previous[key] != value
        for key, value in record.items()
        if key not in {"source", "confidence", "normalization_source"}
    ):
        return False
    previous["end"] = end
    for key in ("source", "normalization_source"):
        if previous[key] != record[key]:
            previous[key] = "mixed_evidence"
    if previous["confidence"] != record["confidence"]:
        previous["confidence"] = None
    return True


def _analysis_input(document: TextDocument) -> tuple[str, dict[str, Any] | None, Any]:
    if not isinstance(document, TextDocument):
        raise TypeError("TextAnalyzer.process expects a TextDocument.")
    if not isinstance(document.text, str) or not isinstance(document.original_text, str):
        raise TypeError("TextDocument.text and original_text must be strings.")
    if not isinstance(document.metadata, dict):
        raise TypeError("TextDocument.metadata must be a dictionary.")
    text = document.text
    if any(character in text for character in "\r\v\f\u0085\u2028\u2029"):
        raise ValueError(
            "TextAnalyzer expects clean text with LF line breaks. Run Stage 01 first if needed."
        )

    preprocessing = document.metadata.get("input_preprocessing", {})
    normalization = document.metadata.get("text_normalization", {})
    previous_analysis = document.metadata.get("text_analysis", {})
    supplied = document.metadata.get("annotations", [])
    if (
        isinstance(normalization, dict)
        and normalization.get("schema_version") == 1
        and normalization.get("normalized_text") == text
        and isinstance(normalization.get("input_text"), str)
        and normalization.get("input_text") != text
    ):
        source = "normalized_text"
        raw = normalization.get("input_offset_mapping")
        local = normalization.get("offset_mapping")
        if raw is not None and local is not None:
            validate_offset_mapping(
                raw, len(normalization["input_text"]), len(document.original_text)
            )
            raw_mapping = link_normalization_mapping(local, raw)
        else:
            raw_mapping = None
        supplied = normalization.get("annotations")
        if supplied is None:
            supplied = document.metadata.get("annotations", [])
    elif isinstance(preprocessing, dict) and (
        preprocessing.get("preprocessed_text") == text
        and preprocessing.get("original_text") == document.original_text
    ):
        source = "preprocessed_text"
        raw_mapping = preprocessing["offset_mapping"]
        supplied = preprocessing.get("annotations", supplied)
    elif isinstance(previous_analysis, dict) and previous_analysis.get("analyzed_text") == text:
        source = "analyzed_text"
        raw_mapping = previous_analysis["offset_mapping"]["original_text"]
        supplied = previous_analysis["annotations"]
    else:
        if isinstance(preprocessing, dict) and preprocessing.get("annotations"):
            raise ValueError("Stage 01 annotations refer to a different input snapshot.")
        source = "document_text"
        raw_mapping = (
            identity_mapping(text, "original_text") if text == document.original_text else None
        )

    if raw_mapping is not None:
        validate_offset_mapping(raw_mapping, len(text), len(document.original_text))
    return source, raw_mapping, supplied


def _annotations(
    supplied: Any, text: str, source: str
) -> tuple[list[Annotation], list[dict[str, Any]]]:
    if not isinstance(supplied, (list, tuple)):
        raise TypeError("Annotations must be a sequence of mappings in current input coordinates.")
    annotations: list[Annotation] = []
    for item in supplied:
        if not isinstance(item, dict):
            raise TypeError("Each annotation must be a mapping.")
        if not isinstance(item.get("kind"), str):
            raise TypeError("Each annotation requires a string kind.")
        start, end = item.get("start"), item.get("end")
        if (
            type(start) is not int
            or type(end) is not int
            or not 0 <= start <= end <= len(text)
            or (start == end and item["kind"] in {"language", "protected", "block"})
        ):
            raise ValueError(f"Invalid annotation offsets: {start!r}, {end!r}.")
        if item.get("coordinate_system", source) != source:
            raise ValueError("Annotation coordinates must refer to the current analysis input.")
        copy = dict(item)
        copy["coordinate_system"] = "analyzed_text"
        if item["kind"] == "language":
            copy["language"] = language_tag(item.get("language"))
        if item["kind"] == "block" and not isinstance(item.get("block_type", "paragraph"), str):
            raise ValueError("Explicit block_type must be a string.")
        annotations.append(copy)
    warnings = []
    active: list[Annotation] = []
    for item in sorted(
        (a for a in annotations if a["kind"] == "language"), key=lambda a: a["start"]
    ):
        active = [other for other in active if other["end"] > item["start"]]
        if any(other["language"] != item["language"] for other in active):
            warnings.append(
                {"code": "CONFLICTING_LANGUAGE_HINTS", "range": [item["start"], item["end"]]}
            )
        active.append(item)
    return annotations, warnings


def _languages(labels: list[str]) -> list[str]:
    return sorted(set(labels) - {"und", "zxx"})


def _context_source(language: str, document_hint: str | None) -> str:
    if language not in {"und", "zxx"}:
        return "sentence"
    return "document_hint" if document_hint else "fallback"
