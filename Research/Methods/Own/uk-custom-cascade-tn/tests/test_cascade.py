from uk_custom_cascade_tn import CustomTNEngine, NormalizationConfig, NormalizationInput


def test_measure_through_all_stages():
    result = CustomTNEngine().normalize(
        NormalizationInput("Маса 5 кг."), NormalizationConfig(engine="custom_cascade")
    )
    assert result.status == "success"
    assert result.normalized_text == "Маса п’ять кілограмів."
