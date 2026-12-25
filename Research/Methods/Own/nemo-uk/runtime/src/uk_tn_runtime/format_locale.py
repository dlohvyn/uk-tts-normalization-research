"""Conservative source-only hints for the sentence-level WFST locale."""
import re

# A country adjective alone can describe a subject rather than the notation.
_HINT = re.compile(
    r"\b(?:(?P<country>американськ|британськ|українськ)\w*\s+"
    r"(?:(?:числов|календарн)\w*\s+)?"
    r"(?:формат|запис|календар|таблиц|звіт|катало[гз]|виданн|приклад|"
    r"перепис|протокол|рейтинг|список|списк|реєстр)\w*"
    r"|(?:формат\w*|запис\w*)\s+(?P<region>США|Великої Британії|України)"
    r"|(?P<tag>en-US|en-GB|uk-UA))\b", re.I
)
_LOCALES = {
    "американськ": "en-US", "сша": "en-US", "en-us": "en-US",
    "британськ": "en-GB", "великої британії": "en-GB", "en-gb": "en-GB",
    "українськ": "uk-UA", "україни": "uk-UA", "uk-ua": "uk-UA",
}
_VALUE = re.compile(
    r"(?<![\w.,/:])(?:"
    r"(?P<slash>[0-9]{1,2}/[0-9]{1,2}(?:/[0-9]{2,4})?)"
    r"|[0-9]+(?:,[0-9]{3})*(?:\.[0-9]+|st|nd|rd|th)"
    r"|[0-9]{1,3}(?:,[0-9]{3})+"
    r")(?![\w/]|[.,][0-9])", re.I
)
_DATE = re.compile(r"\b(?:дат[аеиуіою]|календар\w*|день|місяць)\b", re.I)
_SENTENCE_END = re.compile(r"[.!?;]\s|\n")
_NEGATED = re.compile(r"\b(?:не|замість|крім)\s+$", re.I)


def infer_format_locale(text, protected=()):
    """Return one unambiguous format for the entire request, or defer."""
    hints = list(_HINT.finditer(text))
    if not hints:
        return None
    locales = set()
    for hint in hints:
        if _NEGATED.search(text[:hint.start()]):
            return None
        marker = hint["country"] or hint["region"] or hint["tag"]
        locales.add(_LOCALES[marker.casefold()])
    if len(locales) != 1:
        return None
    locale = locales.pop()
    values = list(_VALUE.finditer(text))
    # A global locale would also reinterpret unrelated decimals or fractions.
    if len(values) != 1:
        return None
    value = values[0]
    hint = hints[-1]
    if hint.end() > value.start() or value.start() - hint.end() > 100:
        return None
    if _SENTENCE_END.search(text[hint.end():value.start()]):
        return None
    if any(lock.start < value.end() and hint.start() < lock.end for lock in protected):
        return None
    if value["slash"] and value["slash"].count("/") == 1 and not _DATE.search(text[:value.start()]):
        return None
    if re.search(r"\b(?:версі\w*|ідентифікатор\w*|артикул\w*|код)\b", text[hint.end():value.start()], re.I):
        return None
    outside = text[:value.start()] + " " + text[value.end():]
    if re.search(r"[0-9][.,/][0-9]", outside):
        return None
    return locale
