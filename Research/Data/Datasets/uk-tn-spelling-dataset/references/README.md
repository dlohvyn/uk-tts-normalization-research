# Джерела

## Нормативні та технічні джерела

- **Національна комісія зі стандартів державної мови. Український правопис. Офіційне видання. Київ, 2026.** Затверджено рішенням від 1 березня 2026 року № 47. Стандарт набрав чинності 28 березня 2026 року. Для датасету важливі § 38 та §§ 105–107 для числівників, §§ 61–62 для абревіатур і графічних скорочень, §§ 155, 161 та 165 для крапки, діапазонів і скісної риски. [Сторінка стандарту](https://mova.gov.ua/diyalnist-i-proyekti/termini/pravopys-ukrainskoi-movy) · [Офіційне видання](https://mova.gov.ua/storage/app/sites/19/2026/rishennja-komisiji/01-03/sdm-ukrayinskii-pravopis-vidannia.pdf) · [Повідомлення про набрання чинності](https://mova.gov.ua/news/ohliad-novyn-natsionalnoi-komisii-zi-standartiv-derzhavnoi-movy-za-berezen-2026-roku)
- **Unicode Consortium. Unicode CLDR 49.** Джерело локалізованих форматів чисел, валют, дат, часу й одиниць. У дослідженні вони слугують підставою для інтерпретації письмових форматів `uk-UA`, `en-GB` і `en-US`. [Випуск CLDR 49](https://cldr.unicode.org/downloads/cldr-49) · [Дані для української](https://www.unicode.org/cldr/charts/49/summary/uk.html) · [UTS № 35, числа](https://www.unicode.org/reports/tr35/tr35-79/tr35-numbers.html) · [UTS № 35, дати](https://www.unicode.org/reports/tr35/tr35-79/tr35-dates.html)
- **ISO 8601-1:2019. Date and time — Representations for information interchange.** Конвенція нумерації тижнів для EXT-DATE-002. [Стандарт ISO](https://www.iso.org/standard/70907.html) · [Пояснення тижневого року в технічному звіті ISO/IEC](https://www.unicode.org/L2/L2002/02259-n961.pdf#page=53)
- **BIPM. The International System of Units (SI).** 9-те видання, версія 4.01 від червня 2026 року. Для `MEASURE` використано правила позначень, префіксів і складених одиниць із розділу 5. [Видання BIPM](https://www.bipm.org/en/si-brochure-9)
- **Наказ Мінекономрозвитку України від 4 серпня 2015 року № 914.** Довідка щодо українських і міжнародних позначень та правил застосування одиниць вимірювання. [Текст акта](https://zakon.rada.gov.ua/laws/show/z1022-15#Text) · [Доступна копія](https://docs.dtkt.ua/doc/z1022-15)
- **NIST. Prefixes for binary multiples.** Пояснення двійкових префіксів і відмінності між позначеннями на кшталт `MiB` та `MB`. Українські читання двійкових одиниць у DEV є кандидатними. [Довідка NIST](https://pml.nist.gov/cuu/Units/binary.html)

Правопис обґрунтовує мовні форми, а CLDR і джерела щодо одиниць — формат та інтерпретацію позначень. Класи, межі спанів, політики читання й критерії покриття визначено у специфікаціях цього дослідження.

## Вимова англійських компонентів

- [Транскрипція example](https://tkgally.github.io/eex-dict/w/example.html) і [вимова node](https://dictionary.cambridge.org/pronunciation/english/node) слугують довідками для наближеної передачі українською.
- [ECMA-404, примітка до назви JSON](https://ecma-international.org/wp-content/uploads/ECMA-404.pdf#page=5) подає словесну вимову назви. Українські наближення для датасету наведено у специфікації Extension.

## Наукові джерела

- Van Esch, D., Sproat, R. (2017). *An Expanded Taxonomy of Semiotic Classes for Text Normalization*. Орієнтир для зіставлення семіотичних класів і виокремлення розширених сценаріїв. [ISCA Archive](https://www.isca-archive.org/interspeech_2017/esch17_interspeech.html)
- Sproat, R., Jaitly, N. (2017). *An RNN Model of Text Normalization*. Постановка задачі TN для TTS і приклад розмічених даних. [ISCA Archive](https://www.isca-archive.org/interspeech_2017/sproat17_interspeech.html)
- Vakulenko, M. (2023). *Normalization of Ukrainian letters, numerals, and measures for natural language processing*. Україномовні аспекти опрацювання літер, числівників і вимірів. [DOI](https://doi.org/10.1093/llc/fqac090)
- Wong, M. та ін. (2025). *PolyNorm: Few-Shot LLM-Based Text Normalization for Text-to-Speech*. Приклад сучасного багатомовного оцінювання TN. [ACL Anthology](https://aclanthology.org/2025.emnlp-industry.6/)

## Джерела природних текстів

- `parlamint` — [ParlaMint-UA](https://k-centre.uacorpus.org/parlamint_ukr.html), українська частина [ParlaMint 5.0](https://www.clarin.si/repository/xmlui/handle/11356/2004), CC BY 4.0. У `document_id` збережено назви файлів засідань.
- `rada` — [офіційний архів текстів законодавства ВРУ](https://data.rada.gov.ua/ogd/zak/perv/text/texts.zip). У `document_id` вказано назву файла в архіві.
- `ukwiki` — [дампи української Вікіпедії](https://dumps.wikimedia.org/ukwiki/), знімок `20261101`. [Індекс атрибуції](ukwiki-attribution.tsv) веде від 491 запису Core TEST і 104 природних записів [Extension TEST v1.0.0](../standard-extension/test/README.md) до версій статей та їхніх історій. Для умов використання див. [правила Wikimedia](https://foundation.wikimedia.org/wiki/Policy:Terms_of_Use) і [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/).

Контрольні суми знімків збережено в [природній підвибірці](../standard-core/test/records/natural.jsonl). Умови повторного використання наведено в [ліцензійному документі](../LICENSE.md).
