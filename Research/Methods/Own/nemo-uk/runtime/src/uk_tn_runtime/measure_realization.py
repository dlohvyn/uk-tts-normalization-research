"""Source-local realization of measurements, dimensions, ratios and rates.

The unit inventory comes from the Ukrainian MEASURE registry. Ambiguous
unitless expressions require an explicit measurement context.
"""
from dataclasses import dataclass
from functools import lru_cache
import re

from nemo_text_processing.text_normalization.uk.taggers.measure_composite import (
    extended_measure_rows, aliases as registered_aliases,
)
from nemo_text_processing.text_normalization.uk.taggers.decimal import _denominators
from .temporal_digit_context import local_context
from .compound_quantities import (
    NUM, START, BOUND, GAP, agreement, context_case, decimal_words, fraction_words,
    is_fraction, number, one, parse_number, scales, realize as realize_spans,
)

_STORAGE = (
    ("kib","KiB","кібібайт","кібібайти","кібібайтів","кібібайта"),
    ("mib","MiB","мебібайт","мебібайти","мебібайтів","мебібайта"),
    ("gib","GiB","гібібайт","гібібайти","гібібайтів","гібібайта"),
    ("tib","TiB","тебібайт","тебібайти","тебібайтів","тебібайта"),
)
_WORDS = dict(zip(
    ("нуль","один","одна","одне","два","дві","три","чотири","п’ять","шість",
     "сім","вісім","дев’ять","десять"),
    (0,1,1,1,2,2,3,4,5,6,7,8,9,10),
))
_ACC_F = {
    "tonne":"тонну", "kwh":"кіловат-годину", "mile":"милю",
    "oz":"унцію", "mph":"милю за годину",
}
# Singular and plural dative, instrumental and locative forms.
_OBLIQUE = {
    "kg":("кілограму","кілограмам","кілограмом","кілограмами","кілограмі","кілограмах"),
    "g":("граму","грамам","грамом","грамами","грамі","грамах"),
    "mg":("міліграму","міліграмам","міліграмом","міліграмами","міліграмі","міліграмах"),
    "tonne":("тонні","тоннам","тонною","тоннами","тонні","тоннах"),
    "km":("кілометру","кілометрам","кілометром","кілометрами","кілометрі","кілометрах"),
    "m":("метру","метрам","метром","метрами","метрі","метрах"),
    "cm":("сантиметру","сантиметрам","сантиметром","сантиметрами","сантиметрі","сантиметрах"),
    "mm":("міліметру","міліметрам","міліметром","міліметрами","міліметрі","міліметрах"),
    "dm":("дециметру","дециметрам","дециметром","дециметрами","дециметрі","дециметрах"),
    "l":("літру","літрам","літром","літрами","літрі","літрах"),
    "ml":("мілілітру","мілілітрам","мілілітром","мілілітрами","мілілітрі","мілілітрах"),
    "percent":("відсотку","відсоткам","відсотком","відсотками","відсотку","відсотках"),
    "byte":("байту","байтам","байтом","байтами","байті","байтах"),
}
for _id, _word in (("kb","кілобайт"),("mb","мегабайт"),("gb","гігабайт"),
                   ("tb","терабайт"),("kib","кібібайт"),("mib","мебібайт"),
                   ("gib","гібібайт"),("tib","тебібайт")):
    _OBLIQUE[_id] = tuple(_word + s for s in ("у","ам","ом","ами","і","ах"))


@dataclass(frozen=True)
class Unit:
    id: str
    gender: str
    nom: tuple[str, str, str]
    fractional: str
    aliases: tuple[str, ...]

    def noun(self, n, case):
        if case == "nom":
            return self.nom[("one","few","many").index(agreement(n))]
        if case == "acc":
            return _ACC_F.get(self.id, self.nom[0]) if one(n) else self.nom[("one","few","many").index(agreement(n))]
        if case == "gen":
            return self.fractional if one(n) else self.nom[2]
        if self.id not in _OBLIQUE:
            raise ValueError("Unsupported oblique unit")
        index = {"dat":0,"ins":2,"loc":4}[case] + (0 if one(n) else 1)
        return _OBLIQUE[self.id][index]


@lru_cache(maxsize=1)
def registry():
    rows = list(extended_measure_rows())
    rows += [dict(id=id, aliases=alias, gender="m", one=singular, few=few,
                  many=many, fractional=fractional)
             for id,alias,singular,few,many,fractional in _STORAGE]
    units, aliases = {}, {}
    for row in rows:
        u = Unit(row["id"], "n" if row["id"] == "permille" else row["gender"], tuple(row[k] for k in ("one","few","many")),
                 row["fractional"], tuple(dict.fromkeys(
                     (*registered_aliases(row), *(row[k] for k in ("one","few","many","fractional"))))))
        units[u.id] = u
        for a in u.aliases:
            if a in aliases and aliases[a] != u.id:
                raise ValueError("Ambiguous measure unit alias: " + a)
            aliases[a] = u.id
    return units, aliases


def alternatives(items):
    return "(?:" + "|".join(re.escape(x) for x in sorted(items,key=lambda x:(-len(x),x))) + ")"


@lru_cache(maxsize=1)
def patterns():
    _, aliases = registry()
    unit = alternatives(aliases)
    gap = GAP + "*"
    number = "(?:" + NUM + ")"
    dimension = re.compile(START + r"(?P<values>" + number + r"(?:" + gap + r"[×xх]" +
        gap + number + r"){1,3})(?:" + gap + r"(?P<unit>" + unit + r"))?" +
        r"(?![\w/×xх]|[.,:][0-9]|[ \u00a0\u202f]*[×xх])")
    ratio = re.compile(START + r"(?P<a>[0-9]{1,6}):(?P<b>[0-9]{1,6})" + BOUND)
    scale = alternatives(scales())
    scaled = re.compile(START + r"(?P<n>" + number + ")" + GAP + r"+" +
        r"(?P<scale>" + scale + ")" + GAP + r"+" + r"(?P<unit>" + unit + ")" + BOUND)
    scaled_range = re.compile(START + r"(?P<from>(?i:від)" + GAP + r"+)?(?P<a>" + number + ")" +
        gap + r"(?P<sep>–|" + GAP + r"+(?i:до)" + GAP + r"+)" + gap +
        r"(?P<b>" + number + ")" + GAP + r"+(?P<scale>" + scale + ")" +
        GAP + r"+(?P<unit>" + unit + ")" + BOUND)
    compound = re.compile(START + r"(?P<a>" + number + ")" + gap + r"(?P<au>" + unit + ")" +
        GAP + r"+(?P<b>" + number + ")" + gap + r"(?P<bu>" + unit + ")" + BOUND)
    tolerance = re.compile(START + r"(?P<a>" + number + ")" + gap + r"±" +
        gap + r"(?P<b>" + number + ")" + gap + r"(?P<unit>" + unit + ")" + BOUND)
    rate = re.compile(START + r"(?P<a>" + number + ")" + gap + r"(?P<au>" + unit + ")" +
        gap + "/" + gap + r"(?P<b>" + number + ")" + GAP + "+" +
        r"(?P<bu>" + unit + ")" + BOUND)
    range_ = re.compile(START + r"(?P<from>(?i:від)" + GAP + r"+)?(?P<a>" + number + ")" +
        r"(?:" + gap + r"(?P<au>" + unit + r"))?" + gap +
        r"(?P<sep>–|" + GAP + r"+(?i:до)" + GAP + r"+)" + gap +
        r"(?P<b>" + number + ")" + gap + r"(?P<bu>" + unit + ")" + BOUND)
    single = re.compile(START + r"(?:(?P<op>≤|≥|<|>|≈)" + gap + r")?(?P<n>" +
        number + ")" + gap + r"(?P<unit>" + unit + ")" + BOUND)
    word = re.compile(START + r"(?P<n>" + alternatives(_WORDS) + ")" + GAP + r"+"
                      r"(?P<unit>KiB|MiB|GiB|TiB|kB|MB|GB|TB)" + BOUND)
    return dimension, ratio, tolerance, rate, range_, single, word, scaled, compound, scaled_range


def decimal(raw_whole, frac, case):
    if case in ("nom","gen","acc"):
        return decimal_words(raw_whole,int(frac),len(frac),case)
    singular, plural = _denominators()[len(frac)]
    is_one = one(int(frac))
    if is_one:
        denominator = singular[:-1] + ("ою" if case == "ins" else "ій")
    else:
        denominator = plural[:-2] + ("ими" if case == "ins" else "им") if case != "loc" else plural
    whole_adj = ({"dat":("цілій","цілим"),"ins":("цілою","цілими"),
                  "loc":("цілій","цілих")}[case][0 if one(raw_whole) else 1])
    return (number(raw_whole,case,"f") + " " + whole_adj + " " +
            number(int(frac),case,"f") + " " + denominator)


def numeric(raw, gender, case="nom", locale=None):
    if raw in _WORDS:
        return number(_WORDS[raw],case,gender)
    if is_fraction(raw):
        return fraction_words(raw,case)
    sign, whole, frac = parse_number(raw,locale)
    if frac is None:
        return sign + number(whole,case,gender)
    return sign + decimal(whole,frac,case)


def quantity(raw, u, case, locale=None):
    if raw in _WORDS:
        return numeric(raw,u.gender,case,locale) + " " + u.noun(_WORDS[raw],case)
    if is_fraction(raw):
        return numeric(raw,"f",case,locale) + " " + u.fractional
    sign, whole, frac = parse_number(raw,locale)
    if frac is not None:
        return numeric(raw,"f",case,locale) + " " + u.fractional
    return sign + number(whole,case,u.gender) + " " + u.noun(whole,case)


_LENGTH = {"km","m","dm","cm","mm","inch","foot","yard","mile"}
_MASS = {"kg","g","mg","tonne","oz","lb"}
_VOLUME = {"l","ml","gal"}
_PAIRS = {("km","m"),("m","cm"),("m","mm"),("dm","cm"),("cm","mm"),
          ("kg","g"),("g","mg"),("tonne","kg"),("l","ml"),("foot","inch")}
def compatible(a,b):
    return a == b or any(a in group and b in group for group in (_LENGTH,_MASS,_VOLUME))


def measure_case(text, start):
    left = re.split(r"[.!?;\n]",text[max(0,start-100):start])[-1]
    if re.search(r"\b(?:на\s+висоті|на\s+відстані|на\s+рівні)\s+$",left,re.I):
        return "gen"
    if re.search(r"\b(?:поставил\w*|розташовал\w*|перебува\w*)\s+на\s+$",left,re.I):
        return "loc"
    if re.search(r"\b(?:обмежили|обмежив|обмежила|обмежено)\s+$",left,re.I):
        return "ins"
    return context_case(text,start)


def scaled_quantity(raw, scale, u, case, locale):
    row = scales()[scale]
    if is_fraction(raw):
        spoken = fraction_words(raw,case)
        scale_noun = row["fractional"]
    else:
        sign,n,frac = parse_number(raw,locale)
        if frac is not None:
            spoken = sign + decimal(n,frac,case)
            scale_noun = row["fractional"]
        else:
            spoken = sign + number(n,case,row["gender"])
            if case == "nom" and n == 1 and scale == "тис.":
                spoken = ""
            scale_noun = ((row["fractional"] if one(n) else row["many"]) if case == "gen"
                          else row[agreement(n)])
    return (spoken + " " if spoken else "") + scale_noun + " " + u.nom[2]


def expressions(text, locale=None):
    units, aliases = registry()
    dim, ratio, tol, rate, range_, single, word, scaled, compound, scaled_range = patterns()
    matches = []
    def add(m, spoken):
        matches.append((m.start(), m.end(), "MEASURE", spoken))
    for m in dim.finditer(text):
        raw = re.split(r"\s*[×xх]\s*",m["values"])
        left, right = local_context(text,m.start(),m.end())
        if not m["unit"] and not re.search(
            r"розмір\w*|габарит\w*|роздільн\w*|екран\w*|диспле\w*",
            left + " " + right,re.I):
            continue
        try:
            if m["unit"]:
                u = units[aliases[m["unit"]]]
                parts = [numeric(x,"m","nom",locale) for x in raw[:-1]]
                parts.append(quantity(raw[-1],u,"nom",locale))
            else:
                parts = [numeric(x,"m","nom",locale) for x in raw]
            add(m," на ".join(parts))
        except (ValueError,KeyError):
            continue
    for m in ratio.finditer(text):
        left, right = local_context(text,m.start(),m.end())
        if int(m["b"]) == 0 or not re.search(
            r"співвідношенн\w*|пропорці\w*|аспект\w*",
            left + " " + right,re.I):
            continue
        try:
            add(m,numeric(m["a"],"m","nom",locale) + " до " + numeric(m["b"],"m","gen",locale))
        except (ValueError,KeyError):
            continue
    for m in tol.finditer(text):
        try:
            u = units[aliases[m["unit"]]]
            add(m,numeric(m["a"],u.gender,"nom",locale) + " плюс-мінус " +
                quantity(m["b"],u,"nom",locale))
        except (ValueError,KeyError):
            continue
    for m in rate.finditer(text):
        try:
            a,b = units[aliases[m["au"]]],units[aliases[m["bu"]]]
            add(m,quantity(m["a"],a,"nom",locale) + " на " + quantity(m["b"],b,"acc",locale))
        except (ValueError,KeyError):
            continue
    for m in scaled.finditer(text):
        try:
            u = units[aliases[m["unit"]]]
            add(m,scaled_quantity(m["n"],m["scale"],u,measure_case(text,m.start()),locale))
        except (ValueError,KeyError):
            continue
    for m in scaled_range.finditer(text):
        if (m["from"] is None and m["sep"] != "–") or (m["from"] and m["sep"] == "–"):
            continue
        try:
            u = units[aliases[m["unit"]]]
            scale = scales()[m["scale"]]
            add(m,"від " + numeric(m["a"],scale["gender"],"gen",locale) + " до " +
                scaled_quantity(m["b"],m["scale"],u,"gen",locale))
        except (ValueError,KeyError):
            continue
    for m in compound.finditer(text):
        try:
            a,b = units[aliases[m["au"]]],units[aliases[m["bu"]]]
            if (a.id,b.id) not in _PAIRS:
                continue
            case = measure_case(text,m.start())
            add(m,quantity(m["a"],a,case,locale) + " " + quantity(m["b"],b,case,locale))
        except (ValueError,KeyError):
            continue
    for m in range_.finditer(text):
        if (m["from"] is None and m["sep"] != "–") or (m["from"] and m["sep"] == "–"):
            continue
        try:
            b = units[aliases[m["bu"]]]
            if m["au"]:
                a = units[aliases[m["au"]]]
                if not compatible(a.id,b.id):
                    continue
                lower = quantity(m["a"],a,"gen",locale)
            else:
                lower = numeric(m["a"],b.gender,"gen",locale)
            add(m,"від " + lower + " до " + quantity(m["b"],b,"gen",locale))
        except (ValueError,KeyError):
            continue
    for pattern in (single, word):
        for m in pattern.finditer(text):
            try:
                u = units[aliases[m["unit"]]]
                op = m.groupdict().get("op")
                case = "nom" if op else measure_case(text,m.start())
                prefix = {"≤":"не більше ніж ","≥":"не менше ніж ","<":"менше ніж ",
                          ">":"більше ніж ","≈":"приблизно "}.get(op,"")
                add(m,prefix + quantity(m["n"],u,case,locale))
            except (ValueError,KeyError):
                continue
    # Longest expression wins at each offset. Exclude literal-copy requests.
    end = -1
    for start, stop, kind, spoken in sorted(matches,key=lambda x:(x[0],-x[1])):
        if start < end:
            continue
        left = re.split(r"[.!?;\n]",text[max(0,start-100):start])[-1]
        right = re.split(r"[.!?;\n]",text[stop:stop+100])[0]
        if re.search(r"\b(?:дослівно|без\s+змін|залиш\w*\s+як\s+є|не\s+чита\w*)\b",left+" "+right,re.I):
            continue
        yield start,stop,kind,spoken
        end = stop


def realize(analysis, selection, protected=(), max_candidates=32):
    return realize_spans(analysis, selection, protected, max_candidates,
                         expression_source=expressions, reason="measure_realization")
