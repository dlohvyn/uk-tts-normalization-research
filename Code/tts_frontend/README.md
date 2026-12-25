# TTS Frontend Toolkit

Модульне програмне забезпечення попереднього опрацювання тексту для систем синтезу мовлення. Версія 0.2.0 переносить спільні контракти й оркестрацію з авторської чорнової реалізації в самостійний пакет поточного репозиторію дисертації.

## Архітектура

```mermaid
flowchart LR
    I[Вхідний текст] --> P[Первинне опрацювання]
    P --> A[Аналіз тексту]
    A --> N[Нормалізація]
    N --> S[Наголошування]
    S --> G[Фонемізація]
    G --> O[Підготовка виходу]
    O --> R[TextDocument / фонетичні одиниці]
```

Клієнт формує послідовність `Pipeline` з об’єктів, що реалізують `Processor.process(TextDocument) -> TextDocument`. Метод `Pipeline.from_stages` задає рекомендований порядок шести етапів. Пропущені етапи не створюються. Вхідний текст зберігається у `original_text`, поточний результат — у `text`, а структуровані проміжні шари та діагностика — у `metadata`.

| Компонент | Контракт для підключення | Реалізація в пакеті |
| --- | --- | --- |
| Первинне опрацювання | `Processor`, `DocumentAdapter` | Опційний засіб технічного очищення `InputPreprocessor` |
| Аналіз | `Processor`, `SentenceSegmenter`, `LanguageDetector`, `LanguageResolver` | `TextAnalyzer` приймає обраний сегментатор та детектор або резолвер. Проста сегментація на основі правил доступна як явно обраний компонент |
| Нормалізація | `TNEngine` | `TextNormalizer`, `TextNormalizationTool`, `EngineRegistry` |
| Наголошування | `StressEngine` | `StressMarker`, `StressMarkingTool`, `StressEngineRegistry` |
| Фонемізація | `G2PEngine` | `Phonemizer`, `PhonemizationTool`, `G2PEngineRegistry` |
| Підготовка виходу | `Processor`, `DocumentAdapter` | `OutputPostprocessor`, `TextOutputAdapter` |

Реєстри створюють екземпляри рушіїв за фабриками, зареєстрованими клієнтом. У реєстрах за замовчуванням є лише нейтральний `identity` для перевірок контрактів. Нормалізацію, наголошування та фонемізацію можна викликати як окремі інструменти або складові конвеєра. Автоматичний режим фонемізації використовує тільки задані клієнтом маршрути за мовами.

## Встановлення та перевірка

Python 3.13. З кореня цього пакета виконати:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -e '.[dev]'
python -m pytest
python examples/configure_pipeline.py
```

Основна залежність — `regex` для опрацювання Unicode. Залежності конкретних моделей і бібліотек належать їхнім адаптерам та конфігураціям виконання.

## Конфігурування

```python
from tts_frontend import Pipeline
from tts_frontend.normalization import NormalizationConfig, TextNormalizer, TextNormalizationTool
from tts_frontend.normalization import EngineRegistry

# adapter — об’єкт, що реалізує TNEngine і викликає потрібний метод.
def configure(adapter):
    registry = EngineRegistry()
    registry.register(adapter.engine_id, lambda: adapter)
    tool = TextNormalizationTool(registry=registry)
    return Pipeline.from_stages(
        normalization=TextNormalizer(
            NormalizationConfig(engine=adapter.engine_id), tool=tool,
        ),
    )
```

[Приклад адаптера](examples/configure_pipeline.py) демонструє реєстрацію зовнішньої функції та її автономне й наскрізне виконання. Для кожного конкретного рушія слід визначити версію, підтримувані мови та одиниці опрацювання, заявлені можливості й формат вихідних даних.

Для моделей із різними залежностями або вимогами до ресурсів адаптер може викликати окремий процес. Контракти `*Input`, `*Result` і `*Capabilities` визначають дані для взаємодії та незалежного оцінювання. Після зміни тексту позиційні анотації мають посилатися на актуальне представлення. Адаптер повинен надати лише ті відображення та лінгвістичні характеристики, які може підтвердити.

## Дослідницькі реалізації

Реєстр підключених методів знаходиться в [Research](../../Research/README.md). Основний метод нормалізації — Nemo-UK. Роль інших авторських та зовнішніх реалізацій визначена в інформаційних файлах [Methods/Own](../../Research/Methods/Own/) і [Methods/External](../../Research/Methods/External/).

Наявні адаптери для основного методу Nemo-UK, нормалізаторів UK-Rule-Based-TN, LilNormalizer-UK v10 і Gemma 3, наголошування LilStressor-UK і Ukrainian Word Stress, фонемізаторів Phonemizer/eSpeak NG та Ukrainian TTS Preprocessing. [Інтеграція та контрольні перевірки](docs/INTEGRATION.md) містить підготовку середовища, приклади конфігурацій усіх чотирьох режимів NeMo-UK і результати реального наскрізного виконання.

[Заміна методів нормалізації](docs/NORMALIZATION_ADAPTERS.md) описує спільний реєстр п’яти реалізацій, включно з експериментальним каскадом, підготовку зафіксованих модельних артефактів та контрольні результати.

[Заміна методів наголошування та фонемізації](docs/PRONUNCIATION_ADAPTERS.md) описує налаштування, перевірки й обмеження eSpeak NG.

[Адаптери визначення мови](docs/LANGUAGE_IDENTIFICATION.md) описують підключення Lingua та fastText до аналізатора тексту.

[Експериментальний каскад та Stanza](docs/CASCADE_AND_STANZA.md) описує підключення UK-Custom-Cascade-TN, альтернативної сегментації й контрольні результати.

<!-- TODO: Підключити решту відібраних нейронних і фонетичних методів. Виконати експериментальне порівняння за методикою дисертації. -->
