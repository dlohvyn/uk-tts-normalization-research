"""Specification fixtures TA-T01–20 and TA-T43–44."""

import pytest

from tts_frontend.analysis import AnalysisConfig, RuleSentenceSegmenter


@pytest.mark.parametrize(
    ("source", "expected"),
    [
        ("", []),
        ("\n\n", []),
        ("Це довгий\nрядок тексту.", ["Це довгий рядок тексту."]),
        ("Перший абзац.\n\nДругий абзац.", ["Перший абзац.", "Другий абзац."]),
        ("— Привіт!\n— Як справи?", ["— Привіт!", "— Як справи?"]),
        ("Перелік:\n1. Перший\n2. Другий", ["Перелік:", "1. Перший", "2. Другий"]),
        ("інфор-\nмація", ["інфор- мація"]),
        ("Реліз 07.12.2026. Далі тест.", ["Реліз 07.12.2026.", "Далі тест."]),
        ("Значення 3.14. Наступне.", ["Значення 3.14.", "Наступне."]),
        ("Версія GPT-4.1 готова.", ["Версія GPT-4.1 готова."]),
        ("Деталі на example.com. Далі.", ["Деталі на example.com.", "Далі."]),
        ("Напишіть на test@example.com.", ["Напишіть на test@example.com."]),
        ("Він живе в м. Київ.", ["Він живе в м. Київ."]),
        ("Mr. Smith arrived. He left.", ["Mr. Smith arrived.", "He left."]),
        ("Т. Г. Шевченко — поет.", ["Т. Г. Шевченко — поет."]),
        (
            "Ми придбали книги тощо. Далі поговоримо.",
            ["Ми придбали книги тощо.", "Далі поговоримо."],
        ),
        ("«Що сталося?» — запитав він.", ["«Що сталося?» — запитав він."]),
        ("Ти серйозно?! Невже?", ["Ти серйозно?!", "Невже?"]),
        ("Незавершене речення", ["Незавершене речення"]),
        ("25\nкг", ["25 кг"]),
        ("Життя... триває.", ["Життя... триває."]),
        ("Сайт (example.com). Далі.", ["Сайт (example.com).", "Далі."]),
        ("Див. e.g. приклад.", ["Див.", "e.g. приклад."]),
    ],
)
def test_sentence_cases(analyze, source, expected):
    doc = analyze(source)
    state = doc.metadata["text_analysis"]
    assert [doc.text[s["start"] : s["end"]] for s in state["sentences"]] == expected
    for item in state["protected_ranges"]:
        sentence = state["sentences"][item["sentence_id"]]
        assert sentence["start"] <= item["start"] < item["end"] <= sentence["end"]
    if not expected:
        assert state["primary_language"] == "und"


def test_preserve_keeps_single_lf(analyze):
    doc = analyze("Це довгий\nрядок тексту.", config=AnalysisConfig(line_break_policy="preserve"))
    assert doc.text == "Це довгий\nрядок тексту."
    assert len(doc.metadata["text_analysis"]["blocks"]) == 2


def test_structure_annotations_override_line_policy(analyze):
    doc = analyze(
        "Intro\ntext.\nTail.",
        config=AnalysisConfig(line_break_policy="preserve"),
        annotations=[{"kind": "block", "start": 0, "end": 11, "block_type": "heading"}],
    )
    assert doc.text == "Intro text.\nTail."
    assert [b["kind"] for b in doc.metadata["text_analysis"]["blocks"]] == ["heading", "paragraph"]


def test_terminal_url_period_is_not_protected(analyze):
    doc = analyze("Деталі на example.com. Далі.")
    ranges = doc.metadata["text_analysis"]["protected_ranges"]
    assert [doc.text[r["start"] : r["end"]] for r in ranges] == ["example.com"]


def test_explicit_protection_and_segmenter_injection(analyze):
    class OnePiece:
        method = "one-piece"

        def segment(self, text, block, protected):
            return [block]

    doc = analyze("One. Two.", segmenter=OnePiece())
    assert len(doc.metadata["text_analysis"]["sentences"]) == 1

    doc = analyze("One. Two.", annotations=[{"kind": "protected", "start": 0, "end": 8}])
    assert len(doc.metadata["text_analysis"]["sentences"]) == 1


def test_reject_split_inside_hard_range(analyze):
    class BadSegmenter:
        method = "bad"

        def segment(self, text, block, protected):
            return [(0, 2), (3, len(text))]

    with pytest.raises(ValueError, match="split protected"):
        analyze(
            "A. B.",
            segmenter=BadSegmenter(),
            annotations=[{"kind": "protected", "start": 0, "end": 4}],
        )


def test_abbreviations_are_replaceable(analyze):
    custom = RuleSentenceSegmenter({"uk": {"prefix": ["інж."], "contextual": []}})
    result = analyze("Це інж. Петро.", segmenter=custom)
    assert len(result.metadata["text_analysis"]["sentences"]) == 1
