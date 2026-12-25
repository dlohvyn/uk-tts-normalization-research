# Адаптери визначення мови

## Методи

| Адаптер | Джерело | Використання |
| --- | --- | --- |
| [LinguaLanguageDetector](../src/tts_frontend/adapters/lingua.py) | `lingua-language-detector` 2.2.0 | Статистичне визначення мови, опційне обмеження набору мов |
| [FastTextLanguageDetector](../src/tts_frontend/adapters/fasttext_lid.py) | `fasttext` 0.9.3, локальна модель `lid.176.ftz` | Класифікація за моделлю на 176 мов |

Обидва адаптери реалізують контракт `LanguageDetector.rank` і передають ранжовані мовні коди та оцінки до `TextAnalyzer`. Модель завантажується під час першого запиту з літерами. Порожні фрагменти та фрагменти без літер повертають порожній список кандидатів.

## Підготовка

З кореня `Code/tts_frontend` використати Python 3.13.

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -e '.[dev,lingua,fasttext]'
```

Для складання Python-зв’язків fastText може знадобитися компілятор C++. Модель fastText потрібно отримати окремо. Адаптер не виконує мережевих запитів.

```bash
mkdir -p .models
curl -fL 'https://dl.fbaipublicfiles.com/fasttext/supervised-models/lid.176.ftz' -o .models/lid.176.ftz
shasum -a 256 .models/lid.176.ftz
```

Очікувана SHA-256 `8f3472cfe8738a7b6099e8e999c3cbfae0dcd15696aac7d7738a8039db603e83`. Приклад і інтеграційний тест перевіряють цю суму. Модель поширюється за [CC BY-SA 3.0](https://creativecommons.org/licenses/by-sa/3.0/). У [документації fastText](https://fasttext.cc/docs/en/language-identification.html) наведено джерела навчальних даних і посилання на повну модель.

## Використання

```bash
python examples/language_identification.py 'Українська мова. English text.' --engine lingua
python examples/language_identification.py 'Українська мова. English text.' --engine fasttext
```

Параметр `--languages uk,en,ru,pl,de` задає кандидатів Lingua. За відсутності списку програмний конструктор `LinguaLanguageDetector()` використовує всі підтримувані Lingua мови. Параметр `--model` задає інший шлях до зафіксованої моделі fastText. Параметр `--context uk` передає контекст документа.

```python
from tts_frontend import Pipeline
from tts_frontend.adapters.lingua import LinguaLanguageDetector
from tts_frontend.analysis import RuleSentenceSegmenter, TextAnalyzer

detector = LinguaLanguageDetector(["uk", "en", "ru", "pl", "de"])
pipeline = Pipeline.from_stages(
    analysis=TextAnalyzer(segmenter=RuleSentenceSegmenter(), detector=detector),
)
document = pipeline.process("Українська мова. English text.")
print(document.metadata["text_analysis"]["languages"])
```

Для fastText замінити створення детектора на `FastTextLanguageDetector(".models/lid.176.ftz", sha256=LID176_FTZ_SHA256)`, імпортувавши обидві назви з `tts_frontend.adapters.fasttext_lid`.

## Поведінка й обмеження

`top_k` задає кількість кандидатів, щонайменше два для оцінювання різниці між першими двома. Оцінки залежать від рушія та набору кандидатів. Пороги `AnalysisConfig.minimum_score` і `minimum_margin` потребують перевірки на цільових даних. Оцінки різних рушіїв не є безпосередньо зіставними показниками точності.

Резолвер аналізує групи слів за письмом і межами цитат у межах контекстного вікна. Перемикання мов у межах одного письма може залишатися нерозпізнаним. Явні мовні анотації мають пріоритет. Числа та захищені фрагменти обробляються політикою аналізатора. Дуже короткі слова й власні назви можуть мати неоднозначні прогнози.

## Перевірка

```bash
TTS_FRONTEND_FASTTEXT_MODEL="$PWD/.models/lid.176.ftz" \
  python -m pytest tests/adapters/test_language_detectors.py -q
```

Тести перевіряють контракт пакетного ранжування, перевірку контрольної суми, порожні входи, конфігурацію та проходження українського й англійського текстів через `TextAnalyzer`. Без змінної середовища реальна перевірка fastText пропускається. Без встановленої Lingua її інтеграційні перевірки пропускаються.

На контрольних реченнях «Українська мова має багату історію.» та «The quick brown fox jumps over the lazy dog.» обидва рушії повернули відповідно `uk` і `en`. На короткому «Це тест.» Lingua з набором `uk,en,ru,pl,de` повернула першим `ru`, fastText — `uk`. Ці приклади перевіряють інтеграцію та не дають оцінки якості на корпусі.
