# Адаптери наголошування та фонемізації

## Доступні методи

| Етап | Ідентифікатор | Реалізація |
| --- | --- | --- |
| Наголошування | `lilstressor_uk` | [LilStressorAdapter](../src/tts_frontend/adapters/lilstressor.py), ONNX Runtime CPU, LilStressor-UK v17 |
| Наголошування | `ukrainian_word_stress` | [UkrainianWordStressAdapter](../src/tts_frontend/adapters/ukrainian_word_stress.py), словниковий режим |
| Фонемізація | `phonemizer_espeak_uk` | [PhonemizerEspeakAdapter](../src/tts_frontend/adapters/phonemizer_espeak.py), eSpeak NG, IPA |
| Фонемізація | `ukrainian_phonemizer` | [UkrainianPhonemizerAdapter](../src/tts_frontend/adapters/ukrainian_phonemizer.py), профіль `senyk-uk-allophonic-v1` |

Адаптери реєструються у відповідних реєстрах. [Приклад](../examples/pronunciation_pipeline.py) обирає нормалізацію, наголошування та фонемізацію незалежно. За замовчуванням нормалізація пропущена. Параметр `--normalizer` підключає обраний нормалізатор.

## Підготовка

З кореня `Code/tts_frontend` створити середовище Python 3.13 та встановити залежності.

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -e '.[dev,stress,lilstressor,espeak]'
METHODS="$(cd ../../Research/Methods && pwd)"
```

Приклад завантажує код із підключених локальних репозиторіїв та перевіряє їхні ревізії. Для Phonemizer потрібна системна бібліотека eSpeak NG з українським голосом. Перевірити доступність можна командами `espeak-ng --version` та `espeak-ng --voices=uk`. Для нестандартного розташування бібліотеки Phonemizer підтримує змінну `PHONEMIZER_ESPEAK_LIBRARY`.

LilStressor використовує локальні файли. Адаптер не завантажує їх автоматично. Для відтворення контрольних перевірок отримати файли за зафіксованою ревізією та перевірити SHA-256.

```bash
MODEL_DIR="$PWD/.models/lilstressor-uk"
REV=9c73870bb46ca8ffc541f27892873f920bb24303
mkdir -p "$MODEL_DIR"
curl -fL "https://huggingface.co/skypro1111/lilstressor-uk/resolve/$REV/model.onnx" -o "$MODEL_DIR/model.onnx"
curl -fL "https://huggingface.co/skypro1111/lilstressor-uk/resolve/$REV/config.json" -o "$MODEL_DIR/config.json"
shasum -a 256 "$MODEL_DIR/model.onnx" "$MODEL_DIR/config.json"
```

Контрольні суми для `model.onnx` та `config.json` відповідно

- `7dc60839f67c7eb583308b5f3f0ae0d00f730a4925e2b3541a1cd78021944ce5`
- `59ab3f7eba4bb4569188ed102af69a69dcfb7d40554d2e89c93df4e85c1c2bc5`

Обидва файли перевіряються під час завантаження адаптера. Модельний кеш `.models/` виключений із Git.

## Перемикання методів

```bash
python examples/pronunciation_pipeline.py 'Мова і слово.' \
  --methods "$METHODS" --stress lilstressor_uk --g2p phonemizer_espeak_uk

python examples/pronunciation_pipeline.py 'Мова і слово.' \
  --methods "$METHODS" --normalizer rule_based \
  --stress ukrainian_word_stress --g2p ukrainian_phonemizer
```

Для NeMo-UK передати `--normalizer nemo_uk --nemo-python /path/to/nemo-uk/.venv/bin/python`. Параметр `--nemo-cache` задає каталог FAR. Для інших нормалізаторів див. [інструкцію](NORMALIZATION_ADAPTERS.md). Значення `identity` пропускає відповідний етап.

Для програмного підключення зробити зафіксовані вихідні пакети доступними Python і зареєструвати фабрики в окремих реєстрах.

```bash
export PYTHONPATH="$METHODS/External/lilstressor-uk:$METHODS/External/phonemizer${PYTHONPATH:+:$PYTHONPATH}"
```

```python
from pathlib import Path
from tts_frontend import Pipeline
from tts_frontend.adapters.lilstressor import LilStressorAdapter
from tts_frontend.adapters.phonemizer_espeak import PhonemizerEspeakAdapter
from tts_frontend.stress import StressEngineRegistry, StressMarker, StressMarkingConfig, StressMarkingTool
from tts_frontend.phonemization import (
    G2PEngineRegistry, PhonemizationConfig, PhonemizationTool, Phonemizer,
)

stress = StressEngineRegistry()
stress.register("lilstressor_uk", lambda: LilStressorAdapter(Path(".models/lilstressor-uk")))
g2p = G2PEngineRegistry()
g2p.register("phonemizer_espeak_uk", PhonemizerEspeakAdapter)

pipeline = Pipeline.from_stages(
    stress_marking=StressMarker(
        StressMarkingConfig(engine="lilstressor_uk"), tool=StressMarkingTool(stress),
    ),
    phonemization=Phonemizer(
        PhonemizationConfig(engine="phonemizer_espeak_uk"), tool=PhonemizationTool(g2p),
    ),
)
document = pipeline.process("Мова і слово.", language="uk")
print(document.text)
print(document.metadata["phonemization"]["units"])
```

## Поведінка та обмеження

LilStressor опрацьовує контекст через ONNX Runtime. Адаптер зберігає наявні знаки U+0301, захищені інтервали й явно позначені іншомовні слова. Для контексту поза вхідним фрагментом використовуються `left_context` і `right_context`. Параметри конструктора `threads` і `min_confidence` керують кількістю потоків та необов’язковим порогом упевненості. Відхилені прогнози позначаються статусом `partial`. Деталі прогнозів містить `diagnostics["words"]`. Упевненість моделі не є виміряною точністю.

Phonemizer використовує український голос eSpeak NG, повертає IPA та фіксує версії рушіїв. eSpeak NG може ігнорувати комбінований знак наголосу й самостійно вибирати вимову. За політикою `preserve` адаптер приймає явний наголос, лише коли можна зіставити слова й кількість голосних та підтвердити збіг позиції основного IPA-наголосу. За розбіжності фрагмент повертається як `RAW_TEXT` зі статусом `partial` і попередженням. Неперевірену відповідність не позначено як успішну. Політика `engine_native` (параметр прикладу `--stress-policy engine_native`) дозволяє eSpeak обрати власний наголос і повідомляє про ігнорування вхідного. `require` вимагає явних наголосів для багатоскладових слів.

Коли кількість фонетичних слів відрізняється від кількості вхідних, результат позначається як `partial`. Перемикання мови, відсутність українського голосу та непідтримувані графеми обробляються контрактом G2P. Профіль eSpeak IPA й профіль української реалізації мають різні набори та способи подання символів. Споживач має враховувати поле `alphabet` і профіль одиниці.

За наявності явного `context_language=uk` невизначені мовні інтервали допускаються до наголошування в консервативному режимі. Явні іншомовні інтервали та нерозмічені цитати залишаються без змін. Строгий режим не використовує контекст для невизначених інтервалів.

## Перевірки

```bash
export TTS_FRONTEND_METHODS_ROOT="$METHODS"
export TTS_FRONTEND_LILSTRESSOR_REPO="$METHODS/External/lilstressor-uk"
export TTS_FRONTEND_LILSTRESSOR_MODEL="$PWD/.models/lilstressor-uk"
export TTS_FRONTEND_PHONEMIZER_REPO="$METHODS/External/phonemizer"
HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 python -m pytest -q -s \
  tests/adapters/test_lilstressor_espeak.py tests/adapters/test_real_lilstressor_espeak.py
```

Контрольні перевірки підтвердили всі чотири поєднання двох методів наголошування та двох фонемізаторів на фразі «Мова і слово.». LilStressor і словниковий метод повернули «Мо́ва і сло́во.». eSpeak NG повернув `mˈoβa ˈiː slˈoβo.`, українська реалізація — `m'ovɑ i sɫ'owo.`. Для «за́мок.» eSpeak NG обрав іншу позицію наголосу, тому в режимі `preserve` повернуто `EXPLICIT_STRESS_UNSUPPORTED`.

Ці приклади перевіряють інтеграцію. Для порівняння якості та швидкодії потрібні незалежні еталонні дані й однакові умови вимірювання.
