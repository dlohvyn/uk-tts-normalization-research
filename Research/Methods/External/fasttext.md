# fastText

- **Призначення** — визначення мови тексту на етапі аналізу TTS Frontend.
- **Джерело** — [fastText](https://github.com/facebookresearch/fastText), [локальний репозиторій](fasttext/), ревізія `1142dc4c4ecbc19cc16eee5cdd28472e689267e6`.
- **Ліцензія коду** — MIT.
- **Модель** — [lid.176.ftz](https://dl.fbaipublicfiles.com/fasttext/supervised-models/lid.176.ftz), стиснена модель на 176 мов, [CC BY-SA 3.0](https://creativecommons.org/licenses/by-sa/3.0/). SHA-256 `8f3472cfe8738a7b6099e8e999c3cbfae0dcd15696aac7d7738a8039db603e83`.
- **Метод** — класифікація тексту з використанням ознак слів і символьних n-грам. [Опис навчальних даних та моделей](https://fasttext.cc/docs/en/language-identification.html).
- **Інтеграція** — [FastTextLanguageDetector](../../../Code/tts_frontend/src/tts_frontend/adapters/fasttext_lid.py), Python-пакет `fasttext==0.9.3`, локальний файл моделі.
- **Обмеження** — прогнози для коротких або змішаних фрагментів потребують перевірки на цільових даних. Модель завантажується окремо від вихідного коду.

[Налаштування і контрольні перевірки](../../../Code/tts_frontend/docs/LANGUAGE_IDENTIFICATION.md).
