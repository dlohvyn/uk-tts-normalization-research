"""Acceptance cases for the ADR-003 caller annotation contract."""

from dataclasses import replace

import pytest

from tts_frontend import (
    Annotation,
    AnnotationCompatibilityError,
    AnnotationPolicy,
    AnnotationRule,
    Pipeline,
    annotation_snapshot_id,
)
from tts_frontend.analysis import RuleSentenceSegmenter, TextAnalyzer
from tts_frontend.normalization import TextNormalizer
from tts_frontend.preprocessing import InputPreprocessor


def make_analyzer():
    class Detector:
        method = "fixture"

        def rank(self, texts):
            return [[] for _ in texts]

    return TextAnalyzer(segmenter=RuleSentenceSegmenter(), detector=Detector())


def pause(text, position, *, required=True):
    return Annotation(
        "pause-1",
        "pause",
        position,
        position,
        annotation_snapshot_id(text),
        {"duration_ms": 250},
        required,
    )


def test_nested_language_resolves_for_legacy_stages_and_keeps_original():
    text = "Вітаю, hello!"
    records = [
        {"kind": "language", "start": 0, "end": 13, "language": "uk", "surface": text},
        {"id": "en", "kind": "language", "start": 7, "end": 12, "language": "en"},
        {
            "id": "auto",
            "kind": "language",
            "start": 7,
            "end": 12,
            "language": "de",
            "source": "tool",
        },
    ]
    document = Pipeline([make_analyzer()]).process(text, annotations=records)
    active = document.metadata["text_analysis"]["annotations"]
    assert [(item["start"], item["end"], item["language"]) for item in active] == [
        (0, 7, "uk"),
        (7, 12, "en"),
        (12, 13, "uk"),
    ]
    assert active[0]["surface"] == text[:7]
    assert active[0]["id"] == active[-1]["id"] == "legacy-1"
    assert "required" not in active[0]
    audit = document.metadata["annotation_input"]
    assert audit["annotations"][0]["surface"] == text
    assert [decision["active_ranges"] for decision in audit["decisions"]] == [
        [[0, 7], [12, 13]],
        [[7, 12]],
        [],
    ]
    assert "id" not in records[0]


@pytest.mark.parametrize("span", [(1, 5), (0, 3)])
def test_equal_priority_language_conflict_fails_before_processing(span):
    first = {"id": "a", "start": 0, "end": 3, "kind": "language", "language": "uk"}
    second = {"id": "b", "start": span[0], "end": span[1], "kind": "language", "language": "en"}
    with pytest.raises(ValueError, match="Conflicting language"):
        Pipeline().process("слово", annotations=[first, second])


def test_equal_point_events_keep_order_and_reusable_rules_keep_originals():
    text = "Це тест."
    first = pause(text, 2)
    second = {"id": "pause-2", "kind": "pause", "start": 2, "end": 2, "duration_ms": 150}
    preset = AnnotationPolicy(
        by_id={"pause-1": AnnotationRule("override", {"duration_ms": 80})},
        by_kind={"pause": AnnotationRule("ignore")},
    )
    pipeline = Pipeline(annotation_policy=preset)
    for _ in range(2):
        document = pipeline.process(text, annotations=[first, second])
        (effective,) = document.metadata["annotations"]
        assert (effective["id"], effective["duration_ms"]) == ("pause-1", 80)
        audit = document.metadata["annotation_input"]
        assert audit["annotations"][0]["payload"]["duration_ms"] == 250
        assert [item["action"] for item in audit["decisions"]] == ["override", "ignore"]
    both = Pipeline().process(text, annotations=[first, second])
    assert [row["id"] for row in both.metadata["annotations"]] == ["pause-1", "pause-2"]


def test_stale_snapshot_duplicate_id_and_split_grapheme_are_rejected():
    with pytest.raises(ValueError, match="snapshot"):
        Pipeline().process("нова", annotations=[pause("мова", 2)])
    with pytest.raises(ValueError, match="duplicate annotation ID"):
        Pipeline().process("мова", annotations=[pause("мова", 1), pause("мова", 2)])
    with pytest.raises(ValueError, match="grapheme cluster"):
        Pipeline().process("ї", annotations=[pause("ї", 1)])
    with pytest.raises(ValueError, match="duration_ms"):
        Pipeline().process(
            "мова",
            annotations=[
                Annotation(
                    "bad", "pause", 1, 1, annotation_snapshot_id("мова"), {"duration_ms": -1}, True
                )
            ],
        )


def test_stage01_projects_required_block_and_pause_using_verified_offsets():
    text = "  Добрии\u0306   день."
    start = text.index("Д")
    end = text.index("   ")
    block = Annotation(
        "block-1",
        "block",
        start,
        end,
        annotation_snapshot_id(text),
        {},
        True,
        surface=text[start:end],
    )
    document = Pipeline([InputPreprocessor(), make_analyzer()]).process(
        text,
        language="uk",
        annotations=[block, pause(text, text.index("день"))],
    )
    assert document.text == "Добрий день."
    first, second = document.metadata["text_analysis"]["annotations"]
    assert (first["id"], first["start"], first["end"], first["surface"]) == (
        "block-1",
        0,
        6,
        "Добрий",
    )
    assert (second["id"], second["start"], second["end"]) == ("pause-1", 7, 7)


def test_stage02_refreshes_surface_on_soft_wrap():
    text = "Доброго\nдня."
    span = Annotation(
        "spoken",
        "language",
        0,
        len(text),
        annotation_snapshot_id(text),
        {"language": "uk"},
        True,
        surface=text,
    )
    document = Pipeline([make_analyzer(), TextNormalizer()]).process(text, annotations=[span])
    assert document.text == "Доброго дня."
    (output,) = document.metadata["text_normalization"]["annotations"]
    assert output["surface"] == document.text


def test_unmapped_preprocessing_pause_obeys_retention_preset():
    text = "До   завтра."
    annotation = pause(text, 3)
    with pytest.raises(AnnotationCompatibilityError, match="pause-1"):
        Pipeline([InputPreprocessor()]).process(text, annotations=[annotation])
    preset = AnnotationPolicy(on_unmapped_required="passthrough", preserve="all")
    document = Pipeline([InputPreprocessor()], annotation_policy=preset).process(
        text,
        annotations=[pause(text, 3, required=False)],
    )
    state = document.metadata["input_preprocessing"]
    assert state["status"] == "skipped" and document.text == text
    assert state["annotations"][0]["start"] == 3 and state["annotations"][0]["required"]
    assert document.metadata["annotation_input"]["annotations"][0]["required"] is False


def test_custom_rewrite_cannot_reuse_unverified_input_annotations():
    class Rewrite:
        def process(self, document):
            return replace(document, text="Нове речення.")

    text = "Це тест."
    with pytest.raises(AnnotationCompatibilityError, match="unverified input annotations"):
        Pipeline([Rewrite()]).process(text, annotations=[pause(text, 2)])


def test_optional_unmapped_pause_leaves_input_audit_and_a_diagnostic():
    text = "До   завтра."
    document = Pipeline([InputPreprocessor()]).process(
        text, annotations=[pause(text, 3, required=False)]
    )
    state = document.metadata["input_preprocessing"]
    assert document.text == "До завтра." and state["annotations"] == []
    assert any(warning.get("annotation_id") == "pause-1" for warning in state["warnings"])
    original = document.metadata["annotation_input"]["annotations"][0]
    assert original["id"] == "pause-1" and original["start"] == 3
