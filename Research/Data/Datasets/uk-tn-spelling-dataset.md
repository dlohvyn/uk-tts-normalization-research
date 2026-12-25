# UK-TN-Spelling-Dataset

**Назва:** Датасет нормалізації українського тексту для TTS.

Авторський репозиторій формалізованих специфікацій, розмітки, наборів даних і методології експериментального дослідження нормалізації українськомовного тексту.

## Репозиторій

| Поле | Значення |
| --- | --- |
| Джерело | [uk-tn-spelling-dataset/](uk-tn-spelling-dataset/) (знімок у цьому репозиторії) |
| Тип підключення | Git submodule |
| Шлях | [uk-tn-spelling-dataset](uk-tn-spelling-dataset/) |
| Гілка джерела | main |
| Зафіксована ревізія | `4dcd65523d6ea935f8c4a0bbfa88809ec5f4790c` (standard-extension-test-v1.0.0) |
| Тег цієї ревізії | standard-extension-test-v1.0.0 (17.12.2026) |
| Доступ | Відкритий знімок у цьому репозиторії (CC BY 4.0 + умови джерел) |
| Умови використання | [LICENSE.md](uk-tn-spelling-dataset/LICENSE.md) |

Тег фіксує реліз Standard Extension TEST, а хеш коміту — повний стан інтегрованого репозиторію. Авторські матеріали мають ліцензію CC BY 4.0, умови використання сторонніх текстів описано окремо у файлі ліцензії.

## Специфікації та методологія

- [Standard Core v1.0](uk-tn-spelling-dataset/standard-core/SPECIFICATION.md) — 13 базових класів, формат розмітки, правила нормалізації.
- [Standard Core — каталог сценаріїв](uk-tn-spelling-dataset/standard-core/SCENARIOS.md).
- [Standard Extension v1.0](uk-tn-spelling-dataset/standard-extension/SPECIFICATION.md) — п’ять додаткових класів, загалом 18 класів і 61 сценарій.
- [Каталог сценаріїв Extension](uk-tn-spelling-dataset/standard-extension/scenarios.json).
- [Методологія](uk-tn-spelling-dataset/METHODOLOGY.md) — формування DEV і TEST, правила анотування, оцінювання та межі перевірок.
- [Мовні й технічні джерела та походження текстів](uk-tn-spelling-dataset/references/README.md).

## Набори даних за зафіксованою ревізією

Характеристики наведено за [README](uk-tn-spelling-dataset/README.md) та документацією репозиторію.

| Набір | Кількість записів | Призначення / статус |
| --- | ---: | --- |
| [Core DEV](uk-tn-spelling-dataset/standard-core/dev.jsonl) | 1 000 | Розроблення й регресійні перевірки базових класів |
| [Core Synthetic DEV](uk-tn-spelling-dataset/standard-core/dev-synthetic.jsonl) | 10 000 | Синтетична робоча вибірка |
| [Extension DEV](uk-tn-spelling-dataset/standard-extension/dev.jsonl) | 768 | Робоча вибірка за 61 сценарієм |
| [Природне доповнення Core](uk-tn-spelling-dataset/standard-core/natural-supplement/README.md) | 180 | З них 133 записи входять до Core TEST, 47 залишено в робочому пулі |
| [Core TEST](uk-tn-spelling-dataset/standard-core/TEST.md) | 1 320 | Робоча редакція повного пакета, окремі режими text-only та metadata-aware |
| [Extension TEST v1.0.0](uk-tn-spelling-dataset/standard-extension/test/README.md) | 735 | Зафіксований реліз, 837 спанів, 61 сценарій |

Наведені набори не підсумовуються, оскільки деякі записи включено до інших пакетів. За документацією, у поточному Core TEST передбачено 1 100 входів у режимі text-only і 50 входів у режимі metadata-aware. Core Synthetic DEV, Extension DEV та Core TEST у цій ревізії відрізняються від відповідних попередніх тегів. Документація окремо описує статус авторського перегляду й незалежного мовного погодження.

## Зв’язок із дисертацією

| Розділ | Використання |
| --- | --- |
| 3.1–3.2 | Формалізація задачі, таксономії, правил, структурних шаблонів та політик читання |
| 3.3–3.8 | Спільна специфікація для авторських методів, адаптації NeMo та інтеграції сторонніх моделей |
| 4.1–4.2 | Характеристика даних, розмітка, версіонування та протокол оцінювання |
| 4.3–4.4 | Компонентне та наскрізне оцінювання нормалізації |
| 4.5–4.7 | Контрольоване оцінювання модифікацій, ресурсних витрат та розширюваності |

Під час сліпого оцінювання за методологією датасету методу передаються відповідні входи, а еталонні дані приєднує оцінювач після отримання прогнозів. Для кожного експерименту потрібно посилатися на зафіксовану ревізію та відповідну вибірку. Контрольні суми опубліковані в [SHA256SUMS](uk-tn-spelling-dataset/SHA256SUMS).

## Пов'язані матеріали

- [План розділу 3](../../Chapter_3_Content_Plan.md)
- [План розділу 4](../../Chapter_4_Content_Plan.md)
- [Індекс специфікацій](../Specifications/README.md)
