"""Verify the F02.2 JSON input boundary and the legacy plain-text entry point."""

import json

import pytest

from tts_frontend import AnnotationPolicy, AnnotationRule, Pipeline, annotation_snapshot_id
from tts_frontend.analysis import RuleSentenceSegmenter, TextAnalyzer
from tts_frontend.normalization import TextNormalizer
from tts_frontend.phonemization import PhonemizationConfig, Phonemizer
from tts_frontend.preprocessing import InputPreprocessor


def make_analyzer():
    class Detector:
        method = "fixture"

        def rank(self, texts):
            return [[] for _ in texts]

    return TextAnalyzer(segmenter=RuleSentenceSegmenter(), detector=Detector())


def request():
    text = "  Вітаю, світе!"
    point = text.index("світе")
    return {
        "schema_version": 1,
        "format": "annotated_text",
        "document_id": "greeting-1",
        "language": "uk",
        "text": text,
        "annotations": [
            {
                "id": "pause-1",
                "kind": "pause",
                "start": point,
                "end": point,
                "payload": {"duration_ms": 250},
                "required": True,
            }
        ],
    }


def test_json_pause_reaches_phonemization_after_verified_preprocessing():
    data = request()
    data["snapshot_id"] = annotation_snapshot_id(data["text"])
    pipeline = Pipeline(
        [
            InputPreprocessor(),
            make_analyzer(),
            TextNormalizer(),
            Phonemizer(PhonemizationConfig(engine="auto", language_engines={"uk": "identity"})),
        ]
    )

    document = pipeline.process_json(json.dumps(data, ensure_ascii=False))

    assert document.original_text == data["text"]
    assert document.text == "Вітаю, світе!"
    assert document.metadata["document_id"] == "greeting-1"
    audit = document.metadata["annotation_input"]
    assert audit["snapshot_id"] == data["snapshot_id"]
    assert audit["annotations"][0]["source"] == "request"
    state = document.metadata["phonemization"]
    assert state["metadata"]["source"]["document_id"] == "greeting-1"
    (pause,) = [unit for unit in state["units"] if unit["unit_type"] == "PAUSE"]
    assert pause["source_start"] == pause["source_end"] == 7
    assert pause["metadata"]["id"] == "pause-1" and pause["metadata"]["duration_ms"] == 250


def test_annotation_policy_stays_with_the_pipeline():
    source = json.dumps(request())
    preset = AnnotationPolicy(by_kind={"pause": AnnotationRule("ignore")})
    document = Pipeline(
        [Phonemizer(PhonemizationConfig(engine="auto", language_engines={"uk": "identity"}))],
        annotation_policy=preset,
    ).process_json(source)
    state = document.metadata["phonemization"]
    assert all(unit["unit_type"] != "PAUSE" for unit in state["units"])
    (decision,) = document.metadata["annotation_input"]["decisions"]
    assert decision["id"] == "pause-1" and decision["action"] == "ignore"


@pytest.mark.parametrize(
    "source",
    ['{"text":', '{"text":"один","text":"два"}', '{"number":NaN}', "[]"],
)
def test_invalid_json_fails_before_any_processor(source):
    class UnexpectedProcessor:
        def process(self, document):
            pytest.fail("Invalid input reached a processor.")

    with pytest.raises((ValueError, TypeError)):
        Pipeline([UnexpectedProcessor()]).process_json(source)


@pytest.mark.parametrize(
    ("changes", "message"),
    [
        ({"format": "ssml"}, "Unsupported format"),
        ({"schema_version": True}, "schema_version"),
        ({"schema_version": 2}, "schema_version"),
        ({"document_id": ""}, "document_id"),
        ({"language": "en US"}, "Invalid language tag"),
        ({"snapshot_id": "old-input"}, "snapshot_id"),
        ({"annotations": None}, "JSON array"),
        ({"tts": {"voice": "some-voice"}}, "Unknown.*tts"),
        ({"annotation_policy": {}}, "Unknown.*annotation_policy"),
    ],
)
def test_request_fields_are_validated(changes, message):
    with pytest.raises((ValueError, TypeError), match=message):
        Pipeline().process_json(json.dumps({**request(), **changes}))


@pytest.mark.parametrize(
    ("changes", "message"),
    [
        ({"end": 999}, "must be a point"),
        ({"start": 999, "end": 999}, "Invalid local range"),
        ({"id": ""}, "annotation ID"),
        ({"required": "yes"}, "must be a boolean"),
        ({"kind": "pausse"}, "kind is unsupported"),
        ({"kind": "language", "start": 2, "end": 7, "payload": {}}, "Invalid language tag"),
        ({"payload": {"voice": "some-voice"}}, "Unknown.*voice"),
        ({"payload": {"duration_ms": -1}}, "nonnegative integer"),
    ],
)
def test_annotation_fields_are_validated(changes, message):
    data = request()
    data["annotations"][0].update(changes)
    with pytest.raises((ValueError, TypeError), match=message):
        Pipeline().process_json(json.dumps(data))


def test_stale_surface_is_rejected_even_when_lengths_match():
    data = request()
    data["annotations"] = [
        {
            "id": "name",
            "kind": "protected",
            "start": 2,
            "end": 7,
            "required": True,
            "payload": {},
            "surface": "Текст",
        }
    ]
    with pytest.raises(ValueError, match=r"annotations\.surface"):
        Pipeline().process_json(json.dumps(data))


def test_empty_text_and_annotation_list_are_valid():
    data = {**request(), "text": "", "annotations": [], "language": None}
    document = Pipeline().process_json(json.dumps(data))
    assert document.text == "" and document.language is None
    assert document.metadata["annotations"] == []


def test_json_envelope_is_literal_at_the_plain_text_entry_point():
    source = json.dumps(request(), ensure_ascii=False)
    assert Pipeline().process(source, language="uk").text == source

    plain = Pipeline(
        [Phonemizer(PhonemizationConfig(engine="auto", language_engines={"uk": "identity"}))]
    ).process("[laugh]", language="uk")
    assert plain.original_text == "[laugh]"
    assert all(
        unit["unit_type"] != "NON_SPEECH" for unit in plain.metadata["phonemization"]["units"]
    )


def test_snapshot_check_detects_an_edit_with_unchanged_length():
    data = request()
    data["snapshot_id"] = annotation_snapshot_id(data["text"])
    data["text"] = data["text"].replace("Вітаю", "Вітай")
    with pytest.raises(ValueError, match="snapshot_id"):
        Pipeline().process_json(json.dumps(data))


def test_non_speech_event_requires_an_explicit_record():
    data = request()
    data["annotations"][0].update(kind="non_speech", payload={"label": "laugh"})
    document = Pipeline(
        [Phonemizer(PhonemizationConfig(engine="auto", language_engines={"uk": "identity"}))]
    ).process_json(json.dumps(data))
    (event,) = [
        unit
        for unit in document.metadata["phonemization"]["units"]
        if unit["unit_type"] == "NON_SPEECH"
    ]
    assert event["metadata"]["label"] == "laugh"
