"""P2.3 identifier WFSTs, context gating and P2.2 compatibility."""
import pytest
from pynini.lib import rewrite

from nemo_text_processing.text_normalization.uk.sentence_candidates import (
    classify_sentence, generate_sentence_candidates, normalize_sentence, prepare_sentence_graphs,
)
from nemo_text_processing.text_normalization.uk.taggers.identifier import (
    contextual_identifier_graph, identifier_graph, strong_identifier_graph,
)

OPTIONS = dict(profile="strict", wfst_extensions=True, identifier_extensions=True)


@pytest.mark.parametrize("written,spoken", [
    ("QF-007", "к’ю еф дефіс нуль нуль сім"),
    ("AB-042", "ей бі дефіс нуль чотири два"),
    ("USB-C", "ю ес бі дефіс сі"),
    ("v3.0.2", "ві три крапка нуль крапка два"),
    ("v4.01", "ві чотири крапка нуль один"),
    ("RTX 4060 Ti", "ар ті екс чотири тисячі шістдесят ті ай"),
    ("ISO 9001", "ай ес оу дев’ять нуль нуль один"),
    ("3-А", "три дефіс а"),
    ("ISBN 978-0-00-000008-8", "ай ес бі ен дев’ять сім вісім дефіс нуль дефіс нуль нуль дефіс нуль нуль нуль нуль нуль вісім дефіс вісім"),
])
def test_strong_relation(written, spoken):
    assert rewrite.one_top_rewrite(written, strong_identifier_graph()) == spoken


@pytest.mark.parametrize("written,spoken", [
    ("000482", "нуль нуль нуль чотири вісім два"),
    ("3.05", "три крапка нуль п’ять"),
    ("LM 7 A", "ел ем сім ей"),
    ("NP 15 B", "ен пі один п’ять бі"),
    ("3-А", "три дефіс а"),
    ("A-123", "ей дефіс один два три"),
    ("FY2024", "еф вай два нуль два чотири"),
    ("AX 20", "ей екс два нуль"),
])
def test_contextual_relation(written, spoken):
    assert rewrite.one_top_rewrite(written, contextual_identifier_graph()) == spoken


@pytest.mark.parametrize("source,expected", [
    ("Код заявки QF-007 підтверджено.", "Код заявки к’ю еф дефіс нуль нуль сім підтверджено."),
    ("Модель RTX 4060 Ti доступна.", "Модель ар ті екс чотири тисячі шістдесят ті ай доступна."),
    ("Версія пакета: v1.0.0.", "Версія пакета: ві один крапка нуль крапка нуль."),
    ("Версія прошивки: 3.05.", "Версія прошивки: три крапка нуль п’ять."),
    ("Модель LM 7 A.", "Модель ел ем сім ей."),
    ("Внутрішній числовий код заявки: 000702.", "Внутрішній числовий код заявки: нуль нуль нуль сім нуль два."),
    ("Код 3-А.", "Код три дефіс а."),
    ("Номер деталі 3-А.", "Номер деталі три дефіс а."),
    ("Код A-123.", "Код ей дефіс один два три."),
    ("Артикул FY2024.", "Артикул еф вай два нуль два чотири."),
    ("Модель AX 20.", "Модель ей екс два нуль."),
])
def test_sentence_classification_and_verbalization(source, expected):
    assert "identifier {" in classify_sentence(source, **OPTIONS)
    assert normalize_sentence(source, **OPTIONS) == expected


@pytest.mark.parametrize("source", [
    "Напишіть дослівно QF-007.", "Пароль: QF-007.",
    "Телефон: 000482.", "Залиште без змін QF-007.",
    "Посилання https://example.com/QF-007.", "Дата 2024-11-12.",
    "Виміряно 2,5 м.", "Запишіть операцію 8/4.",
    "Код 7+2.", "Формула x=2.",
    "Сума платежу — USD 1234567890.", "Сума — UAH 12345.",
    "Сума — GBP 12345.", "Сума — KWD 12345.",
    "Номер служби порятунку — 101.", "Номер деталі — 15.",
    "Адреса інтернет-протоколу четвертої версії: 192.0.2.25.",
    "Фінансовий період: FY2024.",
])
def test_unchanged_p22_boundaries(source):
    assert normalize_sentence(source, **OPTIONS) == normalize_sentence(
        source, profile="strict", wfst_extensions=True)


def test_ambiguous_numeric_code_requires_context():
    source = "Знайдено 123."
    assert normalize_sentence(source, **OPTIONS) == normalize_sentence(
        source, profile="strict", wfst_extensions=True)


def test_opt_in_and_flag_validation():
    source = "Код QF-007."
    assert normalize_sentence(source, **OPTIONS) != normalize_sentence(
        source, profile="strict", wfst_extensions=True)
    with pytest.raises(ValueError):
        normalize_sentence(source, identifier_extensions=True)
    with pytest.raises(ValueError):
        prepare_sentence_graphs(wfst_extensions=True, identifier_extensions=1)


def test_standard_reading_alternative():
    candidates = generate_sentence_candidates("ISO 9001", 8, **OPTIONS)
    assert candidates[0].text == "ай ес оу дев’ять нуль нуль один"
    assert any(c.text == "ай ес оу дев’ять тисяч один" for c in candidates)
