"""Run after applying the extension and installing NeMo."""
import pytest
import pynini
from pynini.lib import rewrite
from nemo_text_processing.text_normalization.normalize import Normalizer
from nemo_text_processing.text_normalization.uk.taggers.cardinal import CardinalFst

@pytest.fixture(scope='module')
def normalizer():
    return Normalizer(input_case='cased', lang='uk', deterministic=True, post_process=False)

@pytest.mark.parametrize(('raw', 'spoken'), [
    ('0', 'нуль'), ('1', 'один'), ('9', 'дев’ять'), ('10', 'десять'),
    ('11', 'одинадцять'), ('19', 'дев’ятнадцять'), ('20', 'двадцять'),
    ('25', 'двадцять п’ять'), ('99', 'дев’яносто дев’ять'), ('100', 'сто'),
    ('101', 'сто один'), ('110', 'сто десять'), ('125', 'сто двадцять п’ять'),
    ('205', 'двісті п’ять'), ('999', 'дев’ятсот дев’яносто дев’ять'),
    ('Я прочитав 25 книжок.', 'Я прочитав двадцять п’ять книжок.'),
    ('Маю 5, а він 10.', 'Маю п’ять, а він десять.'),
    ('Це (25).', 'Це (двадцять п’ять).'), ('«25»', '«двадцять п’ять»'),
    ('Привіт, світе!', 'Привіт, світе!'), ('', ''), ('  ', ''),
    ('001', 'нуль нуль один'), ('1000', 'тисяча'), ('3,14', 'три цілих і чотирнадцять сотих'),
    ('13.12.2026', 'тринадцяте грудня дві тисячі двадцять шостого року'), ('14:30', 'чотирнадцята година тридцять хвилин'), ('3/4', 'три четвертих'),
    ('A25', 'A25'), ('25-А', '25-А'), ('-5', 'мінус п’ять'), ('25%', 'двадцять п’ять відсотків'),
    ('[abc]', '[abc]'), ('"текст"', '"текст"'),
])
def test_sentence(normalizer, raw, spoken, check_normalization):
    check_normalization("sentence", raw, spoken,
                        lambda: normalizer.normalize(raw, punct_post_process=False))

def test_cardinal_domain():
    graph = CardinalFst().graph
    for i in range(1000):
        assert rewrite.one_top_rewrite(str(i), graph)
    for value in ('01', '1000000000000', '3,14', '1 00', '01 234', '1 234 56', '1,234', '1 234\u00a0567'):
        with pytest.raises(rewrite.Error):
            rewrite.one_top_rewrite(value, graph)

def test_cache(tmp_path):
    options = dict(input_case='cased', lang='uk', cache_dir=str(tmp_path), post_process=False)
    first = Normalizer(**options)
    files = sorted(tmp_path.glob('*.far'))
    assert len(files) == 2
    mtimes = [f.stat().st_mtime_ns for f in files]
    second = Normalizer(**options)
    assert first.normalize('25.') == second.normalize('25.') == 'двадцять п’ять.'
    assert mtimes == [f.stat().st_mtime_ns for f in files]

# New examples are development/regression cases, not the independent TEST set.
CARDINAL_CASES = [
    ("1000", "тисяча"),
    ("1001", "тисяча один"),
    ("2000", "дві тисячі"),
    ("4000", "чотири тисячі"),
    ("5000", "п’ять тисяч"),
    ("11000", "одинадцять тисяч"),
    ("12000", "дванадцять тисяч"),
    ("14000", "чотирнадцять тисяч"),
    ("21000", "двадцять одна тисяча"),
    ("22000", "двадцять дві тисячі"),
    ("111000", "сто одинадцять тисяч"),
    ("101000", "сто одна тисяча"),
    ("1234", "тисяча двісті тридцять чотири"),
    ("1000000", "один мільйон"),
    ("2000000", "два мільйони"),
    ("5000000", "п’ять мільйонів"),
    ("1001000", "один мільйон тисяча"),
    ("1000001", "один мільйон один"),
    ("2000000000", "два мільярди"),
    ("1000001001", "один мільярд тисяча один"),
    ("999999999999", "дев’ятсот дев’яносто дев’ять мільярдів "
     "дев’ятсот дев’яносто дев’ять мільйонів "
     "дев’ятсот дев’яносто дев’ять тисяч "
     "дев’ятсот дев’яносто дев’ять"),
    ("-25", "мінус двадцять п’ять"),
    ("−25", "мінус двадцять п’ять"),
    ("+25", "плюс двадцять п’ять"),
    ("+0", "плюс нуль"),
    ("1 500", "тисяча п’ятсот"),
    ("1\u00a0500", "тисяча п’ятсот"),
    ("1\u202f500", "тисяча п’ятсот"),
    ("1 002 003", "один мільйон дві тисячі три"),
    ("-1 234", "мінус тисяча двісті тридцять чотири"),
]


@pytest.fixture(scope="module")
def cardinal():
    return CardinalFst().graph


@pytest.mark.parametrize(("raw", "spoken"), CARDINAL_CASES)
def test_extended_cardinal(cardinal, raw, spoken, check_normalization):
    check_normalization("cardinal_graph", raw, spoken,
                        lambda: rewrite.one_top_rewrite(raw, cardinal))


@pytest.mark.parametrize(("raw", "spoken"), [
    ("Це 1 500.", "Це тисяча п’ятсот."),
    ("Це (1 234).", "Це (тисяча двісті тридцять чотири)."),
    ("Було -25.", "Було мінус двадцять п’ять."),
    ("1 002 003", "один мільйон дві тисячі три"),
    ("1\u00a0500", "тисяча п’ятсот"),
    ("1\u202f500", "тисяча п’ятсот"),
    ("1000000000000", "1000000000000"),
    ("1 00", "1 00"),
    ("01 234", "01 234"),
    ("1 234 56", "1 234 56"),
    ("1 000 000 000 000", "1 000 000 000 000"),
    ("2 3", "2 3"),
    ("2026-12-13", "дві тисячі двадцять шостий рік, тринадцяте грудня"),
])
def test_extended_sentence(normalizer, raw, spoken, check_normalization):
    check_normalization("sentence", raw, spoken,
                        lambda: normalizer.normalize(raw, punct_post_process=False))
