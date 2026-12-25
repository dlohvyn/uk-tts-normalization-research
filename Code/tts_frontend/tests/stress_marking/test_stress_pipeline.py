"""Verify pipeline snapshots and annotation preservation after normalization."""

from dataclasses import replace

from tts_frontend import Pipeline, TextDocument
from tts_frontend.core.offsets import project_source_ranges
from tts_frontend.preprocessing import InputPreprocessor
from tts_frontend.stress import StressMarker, StressMarkingConfig, StressMarkingTool

MOCK = StressMarkingConfig(engine="mock")


def rewritten_document(required=None):
    source = TextDocument.from_text("Вага 25 кг.")
    annotations = (
        [{"kind": "pause", "start": 7, "end": 7, "required": required}]
        if required is not None
        else []
    )
    doc = replace(source, text="Вага двадцять п'ять кілограмів.")
    doc.metadata["text_analysis"] = {
        "schema_version": 1,
        "analyzed_text": source.text,
        "annotations": annotations,
        "language_spans": [{"start": 5, "end": 7, "detected_language": "ru"}],
    }
    doc.metadata["text_normalization"] = {
        "schema_version": 1,
        "input_text": source.text,
        "normalized_text": doc.text,
        "offset_mapping": None,
        "input_annotations": annotations,
        "annotations": None,
    }
    return doc


def test_uses_current_text_after_unaligned_tn_and_keeps_only_local_offsets(mock_tool):
    doc = rewritten_document(required=False)
    marker = StressMarker(MOCK, tool=mock_tool("Вага два́дцять п'ять кілограмів."))
    result = marker.process(doc)
    state = result.metadata["stress_marking"]
    assert result.text == "Вага два́дцять п'ять кілограмів."
    assert state["status"] == "success"
    assert state["input_coordinate_system"] == "normalized_text"
    assert state["input_offset_mapping"] is None
    assert state["annotations"] is None and state["language_spans"] is None
    assert {"STALE_ANNOTATIONS_OMITTED", "STALE_LANGUAGE_SPANS_OMITTED"} <= {
        w["code"] for w in state["warnings"]
    }
    (mark,) = state["stress_annotations"]
    assert project_source_ranges(
        state["offset_mapping"], mark["mark_offset"], mark["mark_offset"] + 1
    ) == [(8, 8)]


def test_lost_required_annotation_fails_without_invoking_engine():
    doc = rewritten_document(required=True)
    marker = StressMarker(StressMarkingConfig(engine="no-engine"))
    result = marker.process(doc)
    state = result.metadata["stress_marking"]
    assert result.text == doc.text
    assert state["status"] == "failed" and not state["metadata"]["engine_invoked"]
    assert state["warnings"][-1]["code"] == "REQUIRED_ANNOTATION_UNAVAILABLE"


def test_explicitly_restored_required_annotation_uses_new_offsets(mock_tool):
    doc = rewritten_document(required=True)
    doc.metadata["annotations"] = [
        {
            "kind": "pause",
            "start": 12,
            "end": 12,
            "required": True,
            "coordinate_system": "normalized_text",
        },
    ]
    result = StressMarker(MOCK, tool=mock_tool("Вага два́дцять п'ять кілограмів.")).process(doc)
    state = result.metadata["stress_marking"]
    assert state["status"] == "success" and state["annotations"][0]["start"] == 13
    assert "annotations" not in result.metadata
    assert state["upstream_annotations"][0]["start"] == 12


def test_identity_does_not_invent_raw_map_after_unaligned_tn():
    doc = rewritten_document()
    state = StressMarker().process(doc).metadata["stress_marking"]
    assert state["status"] == "skipped"
    assert state["input_offset_mapping"] is None
    assert project_source_ranges(state["offset_mapping"], 0, 4) == [(0, 4)]


def test_stage_one_map_retained_independently_of_stress_offsets(mock_tool):
    raw = "\ufeff  Привіт!"
    doc = Pipeline([InputPreprocessor(), StressMarker(MOCK, tool=mock_tool("Приві́т!"))]).process(
        raw
    )
    state = doc.metadata["stress_marking"]
    assert project_source_ranges(state["offset_mapping"], 0, 7) == [(0, 6)]
    assert project_source_ranges(state["input_offset_mapping"], 0, 6) == [(3, 9)]


def test_standalone_and_pipeline_identity_agree():
    raw = "Привіт!"
    expected = StressMarkingTool().mark(raw)
    state = Pipeline([StressMarker()]).process(raw).metadata["stress_marking"]
    assert state["stressed_text"] == expected.stressed_text and state["status"] == expected.status


def test_partial_language_projection_uses_context_only_in_uncovered_words():
    from tts_frontend.stress import StressMarkingInput
    from tts_frontend.stress.policy import eligible_words

    text = "Вага кілограмів слово"
    data = StressMarkingInput(
        text,
        context_language="uk",
        language_spans=[
            {"start": 0, "end": 4, "detected_language": "und"},
            {"start": text.index("слово"), "end": len(text), "detected_language": "ru"},
        ],
    )
    conservative = StressMarkingConfig()
    strict = StressMarkingConfig(missing_language_annotations_policy="strict")
    assert [text[start:end] for start, end in eligible_words(data, conservative)] == ["кілограмів"]
    assert list(eligible_words(data, strict)) == []
