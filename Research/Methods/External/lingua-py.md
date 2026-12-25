# Lingua

- **Призначення** — визначення мови тексту на етапі аналізу TTS Frontend.
- **Джерело** — [Lingua Python](https://github.com/pemistahl/lingua-py), [локальний репозиторій](lingua-py/), ревізія `754ce21122c083a7200763015fdaf7cda8d85453` (v2.2.0).
- **Ліцензія** — Apache-2.0.
- **Метод** — правила письма та статистичне оцінювання на основі символьних n-грам.
- **Інтеграція** — [LinguaLanguageDetector](../../../Code/tts_frontend/src/tts_frontend/adapters/lingua.py), пакет `lingua-language-detector==2.2.0`. Можна обмежити набір мов за ISO 639-1.
- **Обмеження** — якість залежить від довжини фрагмента й набору кандидатів. Результат для коротких та змішаних фрагментів потребує окремого оцінювання.

[Налаштування і контрольні перевірки](../../../Code/tts_frontend/docs/LANGUAGE_IDENTIFICATION.md).
