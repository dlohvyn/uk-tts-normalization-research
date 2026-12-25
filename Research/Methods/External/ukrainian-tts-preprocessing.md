# Ukrainian TTS Preprocessing

## Загальні відомості

- **Призначення:** контекстне наголошування та фонемізація текстів українською мовою для TTS.
- **Автори наукової праці:** Anastasiia Senyk, Mykhailo Lukianchuk, Valentyna Robeiko, Yurii Paniv.
- **Категорія:** зовнішній метод на основі правил, нейронний метод наголошування та еталонний набір даних.
- **Вихідний код:** [lang-uk/ukrainian-tts-preprocessing](https://github.com/lang-uk/ukrainian-tts-preprocessing), [локальний підмодуль](ukrainian-tts-preprocessing/).
- **Ревізія:** `f090a78a2a03fe94840013baafd6073a25dffa47` (гілка `dev`).
- **Ліцензія репозиторію:** Apache-2.0.
- **Роль:** пріоритетний спеціалізований фонемізатор для огляду й інтеграції, джерело методики наголошування та порівняльних даних (3.7.4–3.7.5, 4.8).

## Метод та реалізація

У [науковій статті UNLP 2025](https://aclanthology.org/2025.unlp-1.11/) описано правила фонетичного перетворення українського тексту та контекстний підхід до прогнозування наголосу. Модуль [UkrainianPhonemizer](ukrainian-tts-preprocessing/src/phonemizer/) перетворює текст у фонетичне представлення IPA за мовними правилами. Нейронний компонент [UkrainianStressifier](ukrainian-tts-preprocessing/src/accentor/) використовує модель ByT5 G2P у форматі NVIDIA NeMo. У коді передбачено локальний шлях до моделі. Зовнішній [артефакт T5G2P.nemo](https://huggingface.co/mouseyy/stressifier-byt5-g2p-model/tree/a097481b51d8dfbc9ba5e8ee07cbc74601ebd5c4) зафіксовано як додатковий ресурс для можливого порівняння. У метаданих HF ліцензія ваг не зазначена.

## Ukrainian Lexical Stress Benchmark

- [Еталонний CSV](ukrainian-tts-preprocessing/lexical_stress_benchmark/data/lexical_stress_dataset.csv) містить контекстні речення з наголосами. Згідно з документацією, набір містить 1 026 речень та 6 439 унікальних словоформ.
- [Код оцінювання](ukrainian-tts-preprocessing/lexical_stress_benchmark/) підтримує оцінювання наголосів на рівні слів, речень та неоднозначних словоформ.
- Формат розмітки — `+` після наголошеної голосної. Для спільного конвеєра передбачити перетворення в U+0301 зі збереженням позицій.

## Напрями дослідження

- Формалізація фонетичних правил, вихідний набір символів IPA та сумісність із поточним TTS Frontend.
- Робота з явними наголосами й неоднозначними формами, збереження меж слів.
- Зіставлення зі стандартним бекендом Phonemizer/eSpeak NG, незалежна перевірка відповідності транскрипцій.
- Застосування опублікованого еталонного набору для порівняння LilStressor-UK та Ukrainian Word Stress. Перевірка можливих перетинів із навчальними даними.

**Джерело:** Senyk A., Lukianchuk M., Robeiko V., Paniv Y. Context-Aware Lexical Stress Prediction and Phonemization for Ukrainian TTS Systems. Proceedings of the Fourth Ukrainian Natural Language Processing Workshop (UNLP 2025). [ACL Anthology](https://aclanthology.org/2025.unlp-1.11/).

<!-- TODO: Перевірити умови використання зовнішніх ваг та даних, відтворити методику оцінювання на узгодженому наборі. -->

## Інтеграція у TTS Frontend Toolkit

[UkrainianPhonemizerAdapter](../../../Code/tts_frontend/src/tts_frontend/adapters/ukrainian_phonemizer.py) використовує функцію фонемізації з зафіксованої зовнішньої реалізації через контракт G2PEngine. Перевірено виконання після нормалізації й наголошування, збереження явних наголосів для підтримуваних фрагментів та діагностику несумісних випадків. [Контрольні результати](../../../Code/tts_frontend/docs/INTEGRATION.md).
