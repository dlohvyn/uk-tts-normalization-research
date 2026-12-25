# Stanza

- **Призначення** — сегментація речень українською мовою на етапі структурного аналізу TTS Frontend.
- **Джерело** — [Stanford NLP Group / Stanza](https://github.com/stanfordnlp/stanza), [локальний репозиторій](stanza/), версія 1.15.1, ревізія `53d604d067c507837471354bbee16938585c164b`.
- **Ліцензія коду** — Apache-2.0.
- **Метод** — нейромережевий токенізатор із сегментацією речень, український пакет `iu_nocharlm`. [Документація](https://stanfordnlp.github.io/stanza/tokenize.html).
- **Інтеграція** — [StanzaSentenceSegmenter](../../../Code/tts_frontend/src/tts_frontend/adapters/stanza.py), локальні моделі, CPU. Адаптер зберігає координати та цілісність захищених конструкцій.
- **Роль** — порівняння з алгоритмом сегментації на основі правил і демонстрація замінності компонента.

[Конфігурація, контрольні суми та приклади](../../../Code/tts_frontend/docs/CASCADE_AND_STANZA.md).
