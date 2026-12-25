# Ukrainian custom cascade TN

Extracted from audio-research commit `e6bcedb8527a051578c866072f622cd0e463f9f8`. The five stages detect candidate spans, classify, select, verbalize and reconstruct. Install with `python -m pip install .` using Python 3.13.

```python
from uk_custom_cascade_tn import CustomTNEngine, NormalizationConfig, NormalizationInput

engine = CustomTNEngine()
result = engine.normalize(NormalizationInput("Маса 5 кг."), NormalizationConfig(engine="custom_cascade"))
print(result.normalized_text)
```

Use `uk_custom_cascade_tn.normalization.span_detection.create_default_detector` for detection alone. Run `python -m pytest tests` after installing the package and pytest.
