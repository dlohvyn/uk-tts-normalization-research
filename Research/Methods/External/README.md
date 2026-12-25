# Сторонні методи та моделі

## Нормалізація тексту

| Модель | Пріоритет | Вихідний код | Модельний репозиторій |
| --- | --- | --- | --- |
| [LilNormalizer-UK](lilnormalizer-uk.md) | Пріоритетний | [GitHub submodule](lilnormalizer-uk/) | [HF submodule](lilnormalizer-uk-model/) |
| [Gemma-3-270M-UK-Verbalizer](gemma-3-270m-uk-verbalizer.md) | Пріоритетний | Скрипти у [HF submodule](gemma-3-270m-uk-verbalizer/) | [Hugging Face](https://huggingface.co/skypro1111/gemma-3-270m-uk-verbalizer) |
| [M2M100-UKR-Verbalization](m2m100-ukr-verbalization.md) | Резерв | Приклади навчання та інференсу у картці [HF submodule](m2m100-ukr-verbalization/) | [Hugging Face](https://huggingface.co/skypro1111/m2m100-ukr-verbalization) |

## Наголошування та фонемізація

| Реалізація | Роль | Вихідний код | Модель / дані |
| --- | --- | --- | --- |
| [LilStressor-UK](lilstressor-uk.md) | Пріоритетний нейронний метод наголошування | [GitHub submodule](lilstressor-uk/) | [HF submodule](lilstressor-uk-model/) |
| [Ukrainian Word Stress](ukrainian-word-stress.md) | Словниковий і морфологічний метод наголошування | [GitHub submodule](ukrainian-word-stress/) | Вбудований словник |
| [Ukrainian TTS Preprocessing](ukrainian-tts-preprocessing.md) | Спеціалізований фонемізатор, додатковий метод наголошування й еталонні дані | [GitHub submodule](ukrainian-tts-preprocessing/) | [UNLP 2025 benchmark](ukrainian-tts-preprocessing/lexical_stress_benchmark/) |
| [Phonemizer](phonemizer.md) | Базовий багатомовний фонемізатор | [GitHub submodule](phonemizer/) | [eSpeak NG 1.52.0](https://github.com/espeak-ng/espeak-ng/releases/tag/1.52.0) (залежність) |

[Адаптери наголошування та фонемізації](../../../Code/tts_frontend/docs/PRONUNCIATION_ADAPTERS.md) містять конфігурації та результати інтеграційних перевірок.

## Сегментація речень

| Метод | Роль | Вихідний код |
| --- | --- | --- |
| [Stanza](stanza.md) | Нейромережева сегментація українських текстів | [GitHub submodule](stanza/) |

## Визначення мови

| Метод | Роль | Вихідний код |
| --- | --- | --- |
| [Lingua](lingua-py.md) | Статистичний детектор з обмеженням мов | [GitHub submodule](lingua-py/) |
| [fastText](fasttext.md) | Класифікатор з моделлю lid.176.ftz | [GitHub submodule](fasttext/) |

[Адаптери визначення мови](../../../Code/tts_frontend/docs/LANGUAGE_IDENTIFICATION.md) містять налаштування та результати контрольних перевірок.

## Версії та модельні артефакти

Файл [models.lock.json](models.lock.json) містить точні ревізії моделей, репозиторії коду та контрольні суми й розміри Git LFS-артефактів за метаданими Hugging Face.

Модельні репозиторії підключено як Git submodules із Git LFS-посиланнями на ваги. Це дозволяє переглядати картки, конфігурації та доступний код. Великі ваги завантажуються окремо за зафіксованими ревізіями під час підготовки експериментальних конфігурацій.

Для клонування структури без завантаження Git LFS-артефактів:

```bash
GIT_LFS_SKIP_SMUDGE=1 git submodule update --init --recursive
```

Перед експериментальним запуском зафіксувати формат ваг, версію середовища виконання, конфігурацію інференсу, препроцесинг і відповідні перевірки. Авторські результати, наведені у вихідних картках моделей, слугуватимуть матеріалом огляду; незалежне порівняння проводиться за методикою дисертації.
