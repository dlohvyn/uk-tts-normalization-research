"""P0 source-to-output offset mapping scenarios."""


def test_whitespace_collapse_mapping_matches_the_specification_example(preprocess_text) -> None:
    result = preprocess_text("Ціна:   250грн")
    mapping = result.metadata["input_preprocessing"]["offset_mapping"]

    assert mapping["unit"] == "unicode_code_points"
    assert mapping["source"] == "original_text"
    assert mapping["segments"] == [
        {"output_range": [0, 5], "source_range": [0, 5], "mode": "linear"},
        {"output_range": [5, 6], "source_range": [5, 8], "mode": "range"},
        {"output_range": [6, 12], "source_range": [8, 14], "mode": "linear"},
    ]


def test_crlf_mapping_covers_both_source_codepoints(preprocess_text) -> None:
    result = preprocess_text("a\r\nb")

    assert result.metadata["input_preprocessing"]["offset_mapping"]["segments"] == [
        {"output_range": [0, 1], "source_range": [0, 1], "mode": "linear"},
        {"output_range": [1, 2], "source_range": [1, 3], "mode": "range"},
        {"output_range": [2, 3], "source_range": [3, 4], "mode": "linear"},
    ]


def test_paragraph_separator_one_to_many_mapping(preprocess_text) -> None:
    result = preprocess_text("a\u2029b")

    assert result.text == "a\n\nb"
    assert result.metadata["input_preprocessing"]["offset_mapping"]["segments"] == [
        {"output_range": [0, 2], "source_range": [0, 2], "mode": "linear"},
        {"output_range": [2, 4], "source_range": [1, 3], "mode": "linear"},
    ]


def test_nfc_composition_maps_to_the_full_source_sequence(preprocess_text) -> None:
    result = preprocess_text("і\u0308")

    assert result.metadata["input_preprocessing"]["offset_mapping"]["segments"] == [
        {"output_range": [0, 1], "source_range": [0, 2], "mode": "range"}
    ]


def test_deletion_and_following_repeated_characters_keep_exact_ranges(preprocess_text) -> None:
    result = preprocess_text("aaaa\x00aaaa")

    assert result.text == "aaaaaaaa"
    assert result.metadata["input_preprocessing"]["offset_mapping"]["segments"] == [
        {"output_range": [0, 4], "source_range": [0, 4], "mode": "linear"},
        {"output_range": [4, 8], "source_range": [5, 9], "mode": "linear"},
    ]


def test_noise_removal_then_nfc_composes_mapping_to_original(preprocess_text) -> None:
    result = preprocess_text("і\x00\u0308")
    state = result.metadata["input_preprocessing"]

    assert result.text == "ї"
    assert state["offset_mapping"]["segments"] == [
        {"output_range": [0, 1], "source_range": [0, 3], "mode": "range"}
    ]
    assert [item["rule_id"] for item in state["transformations"]] == [
        "remove_c0_control",
        "normalize_unicode_nfc",
    ]


def test_mapping_for_empty_result_is_empty(preprocess_text) -> None:
    result = preprocess_text(" \t")

    assert result.text == ""
    assert result.metadata["input_preprocessing"]["offset_mapping"]["segments"] == []


def test_equal_length_unicode_reordering_is_not_marked_as_linear(preprocess_text) -> None:
    result = preprocess_text("\u0315\u0300")

    assert result.text == "\u0300\u0315"
    assert result.metadata["input_preprocessing"]["offset_mapping"]["segments"] == [
        {"output_range": [0, 2], "source_range": [0, 2], "mode": "range"}
    ]
