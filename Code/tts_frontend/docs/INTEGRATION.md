# Інтеграція NeMo-UK, наголошування та фонемізації

Для вибору LilStressor-UK і Phonemizer/eSpeak NG див. [адаптери наголошування та фонемізації](PRONUNCIATION_ADAPTERS.md).

## Реалізовані адаптери

| Етап | Адаптер | Залежність |
| --- | --- | --- |
| Нормалізація | [NemoUKAdapter](../src/tts_frontend/adapters/nemo_uk.py) | Окреме підготовлене середовище NeMo-UK (`uk_tn_runtime`, NeMo Text Processing, Pynini) |
| Наголошування | [UkrainianWordStressAdapter](../src/tts_frontend/adapters/ukrainian_word_stress.py) | Ukrainian Word Stress 2.1.0, словниковий режим (`marisa-trie`) |
| Фонемізація | [UkrainianPhonemizerAdapter](../src/tts_frontend/adapters/ukrainian_phonemizer.py) | Функція `UkrainianPhonemizer.phonemize` з окремого репозиторію Ukrainian TTS Preprocessing |

Кожний адаптер реєструється клієнтом у відповідному реєстрі. Метод `Pipeline.from_stages` формує послідовність обраних компонентів. [Приклад конфігурування](../examples/nemo_uk_pipeline.py) використовує однаковий інструмент для автономної нормалізації та для виконання етапу в конвеєрі.

NeMo-UK працює в окремому Python-процесі, оскільки його підготовлене середовище використовує Python 3.11, тоді як ядро конвеєра використовує Python 3.13. [Worker](../src/tts_frontend/adapters/_nemo_uk_worker.py) обмінюється JSON-повідомленнями з адаптером. Один процес повторно використовується для однакової конфігурації; метод `close()` або контекстний менеджер звільняє ресурси. Підтримуються режими `deterministic_routed`, `rules`, `hybrid_pll` та `hybrid_spacy_pll`. Конфігурації режиму, кешу FAR, обчислювального пристрою, семантичної голови та профілю оптимізації передаються через `NormalizationConfig.engine_options["runtime_config"]`.

NeMo-UK повертає нативні діагностичні дані вибору читань, причини відмови від перетворення, захищені інтервали та відомості про середовище. Відмова від неоднозначної вербалізації позначається статусом `partial` і попередженням `NEMO_UK_ABSTAINED`. Явно захищений інтервал залишається без змін у контекстних режимах. Для зміненого тексту адаптер публікує позиційне відображення лише за наявності достовірного результату; поточна реалізація надає точне тотожне відображення для незміненого тексту. Запити з обов’язковим перенесенням анотацій обробляються за політикою сумісності ядра.

Словниковий адаптер використовує зафіксовану політику `dictionary` / `skip`, додає знак U+0301 до допустимих слів і повертає кількість перевірених, позначених і незмінених слів. Для фонемізації використовується нативний профіль `senyk-uk-allophonic-v1`. Адаптер перевіряє сумісність явних наголосів із правилами зовнішньої реалізації. Якщо правила можуть перемістити акут між сусідніми голосними або втратити знак, відповідний фрагмент залишається raw text із попередженням.

## Відтворення

З кореня `Code/tts_frontend` підготувати середовище:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -e '.[dev,stress]'
```

NeMo-UK підготувати відповідно до [власної інструкції](../../../Research/Methods/Own/nemo-uk/docs/setup.md). Для гібридних режимів потрібне заздалегідь підготовлене середовище й модельні артефакти з `./setup.sh --hybrid`. Можна скористатися існуючим локальним середовищем того самого зафіксованого коміту. У прикладі `NEMO_ROOT` позначає шлях до такого репозиторію, `CACHE_DIR` — доступний для запису кеш FAR.

```bash
NEMO_ROOT=/path/to/prepared/nemo-uk
CACHE_DIR="$NEMO_ROOT/.cache/regression"
RESEARCH_ROOT="$(cd ../../Research && pwd)"

python examples/nemo_uk_pipeline.py 'Вага 5 кг.' \
  --nemo-python "$NEMO_ROOT/.venv/bin/python" \
  --cache-dir "$CACHE_DIR" \
  --stress-repo "$RESEARCH_ROOT/Methods/External/ukrainian-word-stress" \
  --g2p-repo "$RESEARCH_ROOT/Methods/External/ukrainian-tts-preprocessing"
```

Аргументи `--stress-repo` та `--g2p-repo` підключають відповідні етапи й перевіряють ревізії зовнішніх репозиторіїв. Приклад за замовчуванням використовує `rules` та CPU. Для гібридної конфігурації до тієї самої команди додати:

```bash
--mode hybrid_spacy_pll \
--semantic-head "$NEMO_ROOT/.cache/semantic-head-v2.json" \
--optimization-profile h2e
```

Конфігурація `--mode hybrid_pll` застосовує інший контекстний механізм, доступний у тому самому середовищі NeMo-UK. `--mode deterministic_routed` виконує детермінований маршрут. Результат прикладу містить JSON зі станами нормалізації, наголошування та фонемізації.

## Контрольні перевірки

Автономні модульні тести виконуються командою `python -m pytest`. Для інтеграційних тестів із реальними методами задати шляхи до їхніх підготовлених середовищ та вихідних репозиторіїв:

```bash
export TTS_FRONTEND_NEMO_PYTHON="$NEMO_ROOT/.venv/bin/python"
export TTS_FRONTEND_NEMO_CACHE_DIR="$CACHE_DIR"
export TTS_FRONTEND_NEMO_SEMANTIC_HEAD="$NEMO_ROOT/.cache/semantic-head-v2.json"
export TTS_FRONTEND_STRESS_REPO="$RESEARCH_ROOT/Methods/External/ukrainian-word-stress"
export TTS_FRONTEND_G2P_REPO="$RESEARCH_ROOT/Methods/External/ukrainian-tts-preprocessing"
HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 python -m pytest -q -s
```

Реальні перевірки відтворено з NeMo-UK v1.2.0 (`35b281b9d8c795b389e2de068a3be0b145125cfc`), Python 3.11.14, `uk-tn-runtime` 0.1.0, NeMo Text Processing 1.1.0 і Pynini 2.1.7, відбиток граматики `e877acb5de764d845364`. Гібридні режими використовували CPU, профіль `h2e` та підготовлену семантичну голову. Словниковий ресурс — `541d33edf89042913006c50968f91fd48a2b71db`; фонемізатор — `f090a78a2a03fe94840013baafd6073a25dffa47`.

| Вхід | Режим | Фактичний вихід | Статус |
| --- | --- | --- | --- |
| Вага 5 кг. | rules | Вага п’ять кілограмів. | success |
| Я маю 2 книжки. | deterministic_routed | Я маю два книжки. | success |
| Я маю 2 книжки. | rules | Я маю 2 книжки. | partial |
| Я маю 2 книжки. | hybrid_pll | Я маю дві книжки. | success |
| Я маю 2 книжки. | hybrid_spacy_pll | Я маю дві книжки. | success |
| Код 42, кількість: 5. (захищено 42) | rules | Код 42, кількість: п’ять. | success |

Наскрізний контрольний приклад:

| Етап | Вихід |
| --- | --- |
| Вхід | Вага 5 кг. |
| NeMo-UK (`rules`) | Вага п’ять кілограмів. |
| Ukrainian Word Stress | Вага п’ять кілогра́мів. |
| Ukrainian TTS Preprocessing | `vɑɦɑ pjɑtʲ kʲiɫoɦr'ɑmʲiw.` |

Словниковий метод не встановив наголос у слові «Вага». Фонемізація виконана з попередженням про відсутність підтверджених мовних меж після нормалізації. Такі контрольні приклади підтверджують виконання програмних контрактів, відтворення конкретних виходів та передавання проміжних представлень. Для висновків щодо якості потрібне порівняльне оцінювання за методикою розділу 4.
