"""Whole-span MONEY and DURATION readings with explicit units and ranges.

This pass uses the Ukrainian cardinal and decimal relations. It never converts
units, rounds amounts, sorts bounds or infers an unspecified currency.
"""
from dataclasses import dataclass, replace
from functools import lru_cache
import re

from pynini.lib import rewrite
from nemo_text_processing.text_normalization.uk.candidates import Candidate
from nemo_text_processing.text_normalization.uk.contracts import Span
from nemo_text_processing.text_normalization.uk.hypothesis_analysis import Alternative
from nemo_text_processing.text_normalization.uk.contextual_selection import Decision
from nemo_text_processing.text_normalization.uk.reconstruction import Choice, reconstruct
from nemo_text_processing.text_normalization.uk.taggers.decimal import _denominators
from nemo_text_processing.text_normalization.uk.taggers.fraction import VULGAR
from nemo_text_processing.text_normalization.uk.taggers.ordinal import ordinal_graph
from nemo_text_processing.text_normalization.uk.taggers.duration_extended import extended_duration_rows
from nemo_text_processing.text_normalization.uk.taggers.scales import scale_rows
from .protection import intersects, verify_protected_selection
from .temporal_realization import _read
from .temporal_digit_context import local_context, temporal_label


def one(n):
    return n % 10 == 1 and n % 100 != 11


def agreement(n):
    return "one" if one(n) else "few" if n % 10 in (2, 3, 4) and n % 100 not in (12, 13, 14) else "many"


@dataclass(frozen=True)
class Unit:
    id: str
    kind: str
    gender: str
    nom: tuple[str, str, str]
    gen: tuple[str, str]
    acc_one: str
    loc: tuple[str, str]
    aliases: tuple[str, ...]
    order: int = 0
    precision: int = 0
    minor: str | None = None


def unit(id, kind, gender, nom, gen, acc, loc, aliases, **kwargs):
    return Unit(id, kind, gender, tuple(nom.split("|")), tuple(gen.split("|")),
                acc, tuple(loc.split("|")), tuple(aliases.split("|")), **kwargs)


# Currency names are explicit. Bare dollar and yen symbols are accepted only
# when the surrounding text does not identify a conflicting currency.
MONEY = (
    unit("UAH","MONEY","f","гривня|гривні|гривень","гривні|гривень","гривню",
         "гривні|гривнях","UAH|₴|грн|гривня|гривні|гривень",precision=2,minor="UAH.cent"),
    unit("USD","MONEY","m","долар США|долари США|доларів США","долара США|доларів США","долар США",
         "доларі США|доларах США","USD|US$|$|долар США|долари США|доларів США",precision=2,minor="USD.cent"),
    unit("EUR","MONEY","m","євро|євро|євро","євро|євро","євро",
         "євро|євро","EUR|€|євро",precision=2,minor="EUR.cent"),
    unit("PLN","MONEY","m","злотий|злоті|злотих","злотого|злотих","злотий",
         "злотому|злотих","PLN|zł|злотий|злоті|злотих",precision=2,minor="PLN.grosz"),
    unit("GBP","MONEY","m","фунт стерлінгів|фунти стерлінгів|фунтів стерлінгів",
         "фунта стерлінгів|фунтів стерлінгів","фунт стерлінгів","фунті стерлінгів|фунтах стерлінгів",
         "GBP|£|фунт стерлінгів|фунтів стерлінгів",precision=2,minor="GBP.penny"),
    unit("JPY","MONEY","f","єна|єни|єн","єни|єн","єну","єні|єнах",
         "JPY|¥|єна|єни|єн",precision=0),
    unit("KWD","MONEY","m","кувейтський динар|кувейтські динари|кувейтських динарів",
         "кувейтського динара|кувейтських динарів","кувейтський динар",
         "кувейтському динарі|кувейтських динарах","KWD|кувейтський динар|кувейтських динарів",
         precision=3,minor="KWD.fils"),
    unit("CAD","MONEY","m","канадський долар|канадські долари|канадських доларів",
         "канадського долара|канадських доларів","канадський долар",
         "канадському доларі|канадських доларах","CAD|канадський долар|канадських доларів",
         precision=2,minor="CAD.cent"),
    unit("CHF","MONEY","m","швейцарський франк|швейцарські франки|швейцарських франків",
         "швейцарського франка|швейцарських франків","швейцарський франк",
         "швейцарському франку|швейцарських франках","CHF|швейцарський франк|швейцарських франків",
         precision=2,minor="CHF.cent"),
)
MINOR = (
    unit("UAH.cent","MONEY","f","копійка|копійки|копійок","копійки|копійок","копійку",
         "копійці|копійках","коп|копійка|копійки|копійок"),
    unit("USD.cent","MONEY","m","цент|центи|центів","цента|центів","цент",
         "центі|центах","¢"),
    unit("EUR.cent","MONEY","m","цент|центи|центів","цента|центів","цент",
         "центі|центах","євроцент|євроценти|євроцентів"),
    unit("PLN.grosz","MONEY","m","грош|гроші|грошів","гроша|грошів","грош",
         "гроші|грошах","gr|грош|гроші|грошів"),
    unit("GBP.penny","MONEY","m","пенні|пенні|пенні","пенні|пенні","пенні",
         "пенні|пенні","p|пенні"),
    unit("KWD.fils","MONEY","m","філс|філси|філсів","філса|філсів","філс",
         "філсі|філсах","філс|філси|філсів"),
    unit("CAD.cent","MONEY","m","цент|центи|центів","цента|центів","цент",
         "центі|центах",""),
    unit("CHF.cent","MONEY","m","сантим|сантими|сантимів","сантима|сантимів","сантим",
         "сантимі|сантимах",""),
)


@lru_cache(maxsize=1)
def units():
    result = {u.id: u for u in MONEY + MINOR}
    acc = {"hour":"годину","minute":"хвилину","second":"секунду","millisecond":"мілісекунду"}
    loc = {"year":"році|роках","month":"місяці|місяцях","week":"тижні|тижнях",
           "day":"дні|днях","hour":"годині|годинах","minute":"хвилині|хвилинах",
           "second":"секунді|секундах","millisecond":"мілісекунді|мілісекундах"}
    extra = {
        "year": ("року","р.","yrs","year","years"),
        "month": ("міс.","mth","mths","month","months"),
        "week": ("тиж.","wks","week","weeks"),
        "day": ("дн.","day","days"),
        "hour": ("hr","hrs","hour","hours"),
        "minute": ("mins","minute","minutes"),
        "second": ("sec","secs","second","seconds"),
        "millisecond": ("millisecond","milliseconds"),
    }
    for i, row in enumerate(extended_duration_rows()):
        id = row["id"]
        aliases = tuple(dict.fromkeys(row["aliases"].split("|") +
            [row[k] for k in ("one","few","many","fractional")] +
            [acc.get(id,row["one"])] + list(extra.get(id, ())) +
            list(loc[id].split("|")) + list(OBLIQUE[id])))
        result[id] = Unit(id,"DURATION",row["gender"],
            tuple(row[k] for k in ("one","few","many")),
            (row["fractional"],row["many"]),acc.get(id,row["one"]),
            tuple(loc[id].split("|")),aliases,i)
    return result


@lru_cache(maxsize=8192)
def number(n, case, gender):
    if n >= 10**12:
        high, rest = divmod(n, 10**12)
        forms = {
            "nom": ("трильйон","трильйони","трильйонів"),
            "acc": ("трильйон","трильйони","трильйонів"),
            "gen": ("трильйона","трильйонів","трильйонів"),
            "dat": ("трильйону","трильйонам","трильйонам"),
            "ins": ("трильйоном","трильйонами","трильйонами"),
            "loc": ("трильйоні","трильйонах","трильйонах"),
        }
        head = "" if high == 1 and case in ("nom","acc") else number(high,case,"m") + " "
        head += forms[case][("one","few","many").index(agreement(high))]
        return head + (" " + number(rest,case,gender) if rest else "")
    spoken = _read("cardinal", n, case, gender)
    if case in ("nom", "acc"):
        spoken = re.sub(r"^один (мільйон|мільярд|трильйон)\b", r"\1", spoken)
    return spoken


# Dative and instrumental forms used after explicit governing predicates.
OBLIQUE = {
    "UAH": ("гривні","гривням","гривнею","гривнями"),
    "USD": ("долару США","доларам США","доларом США","доларами США"),
    "EUR": ("євро","євро","євро","євро"),
    "PLN": ("злотому","злотим","злотим","злотими"),
    "GBP": ("фунту стерлінгів","фунтам стерлінгів","фунтом стерлінгів","фунтами стерлінгів"),
    "JPY": ("єні","єнам","єною","єнами"),
    "KWD": ("кувейтському динару","кувейтським динарам","кувейтським динаром","кувейтськими динарами"),
    "CAD": ("канадському долару","канадським доларам","канадським доларом","канадськими доларами"),
    "CHF": ("швейцарському франку","швейцарським франкам","швейцарським франком","швейцарськими франками"),
    "UAH.cent": ("копійці","копійкам","копійкою","копійками"),
    "USD.cent": ("центу","центам","центом","центами"),
    "EUR.cent": ("центу","центам","центом","центами"),
    "PLN.grosz": ("грошу","грошам","грошем","грошами"),
    "GBP.penny": ("пенні","пенні","пенні","пенні"),
    "KWD.fils": ("філсу","філсам","філсом","філсами"),
    "CAD.cent": ("центу","центам","центом","центами"),
    "CHF.cent": ("сантиму","сантимам","сантимом","сантимами"),
    "year": ("року","рокам","роком","роками"),
    "month": ("місяцю","місяцям","місяцем","місяцями"),
    "week": ("тижню","тижням","тижнем","тижнями"),
    "day": ("дню","дням","днем","днями"),
    "hour": ("годині","годинам","годиною","годинами"),
    "minute": ("хвилині","хвилинам","хвилиною","хвилинами"),
    "second": ("секунді","секундам","секундою","секундами"),
    "millisecond": ("мілісекунді","мілісекундам","мілісекундою","мілісекундами"),
}


def noun(u, n, case):
    if case in ("dat", "ins"):
        return OBLIQUE[u.id][(0 if case == "dat" else 2) + (0 if one(n) else 1)]
    if case == "gen":
        return u.gen[0 if one(n) else 1]
    if case == "loc":
        return u.loc[0 if one(n) else 1]
    if case == "acc" and one(n):
        return u.acc_one
    return u.nom[("one", "few", "many").index(agreement(n))]


def integer(n, u, case):
    return number(n, case, u.gender) + " " + noun(u, n, case)


def decimal_words(whole, fraction, width, case):
    singular, plural = _denominators()[width]
    den = singular if one(fraction) else plural
    if case not in ("nom","gen","acc"):
        raise ValueError("Unsupported decimal case")
    if case == "gen":
        if one(fraction):
            den = den[:-1] + "ої"
        return (number(whole,"gen","f") + (" цілої " if one(whole) else " цілих ")
                + number(fraction,"gen","f") + " " + den)
    if case == "acc":
        if one(fraction):
            den = den[:-1] + "у"
        return (number(whole,"acc","f") + (" цілу " if one(whole) else " цілих ")
                + number(fraction,"acc","f") + " " + den)
    return (number(whole,"nom","f") + (" ціла " if one(whole) else " цілих ")
            + number(fraction,"nom","f") + " " + den)


def parse_number(raw, locale=None):
    sign = ""
    if raw[:1] in ("+", "-", "−"):
        sign, raw = ("плюс " if raw[0] == "+" else "мінус "), raw[1:]
    raw = re.sub(r"[ \u00a0\u202f]", "", raw)
    if "," in raw and "." in raw:
        sep = "," if raw.rfind(",") > raw.rfind(".") else "."
        grouping = "." if sep == "," else ","
        raw = raw.replace(grouping, "")
    elif re.fullmatch(r"[1-9][0-9]{0,2}(?:,[0-9]{3})+", raw) and (
            locale in ("en-US","en-GB") or raw.count(",") > 1):
        raw = raw.replace(",", "")
    parts = re.split(r"[.,]", raw)
    if len(parts) > 2 or not all(p.isascii() and p.isdigit() for p in parts):
        raise ValueError("Invalid quantity")
    if len(parts[0]) > 15 or len(parts[0]) > 1 and parts[0][0] == "0":
        raise ValueError("Unsupported integer representation")
    if len(parts) == 2 and not 1 <= len(parts[1]) <= 6:
        raise ValueError("Unsupported precision")
    return sign, int(parts[0]), parts[1] if len(parts) == 2 else None


@lru_cache(maxsize=4)
def ordinal_graph_for(form):
    return ordinal_graph(form)


def fraction_words(raw, case):
    sign = ""
    if raw[:1] in ("+", "-", "−"):
        sign, raw = ("плюс " if raw[0] == "+" else "мінус "), raw[1:]
    whole = None
    mixed = re.fullmatch(r"([0-9]{1,3})[   ]+(.+)", raw)
    if mixed:
        whole, raw = int(mixed[1]), mixed[2]
    if "⁄" in raw:
        raw = raw.translate(str.maketrans(SUPER + SUB + "⁄", "0123456789" * 2 + "/"))
    if raw[-1:] in VULGARS:
        if len(raw) > 1:
            whole = int(raw[:-1])
        raw = rewrite.one_top_rewrite(raw[-1], VULGAR)
    m = re.fullmatch(r"([0-9]{1,4})/([0-9]{1,4})", raw)
    if not m:
        raise ValueError("Unsupported fraction")
    n, d = map(int, m.groups())
    if not 0 < n < d <= 9999:
        raise ValueError("Invalid fraction")
    if case not in ("nom","gen","acc"):
        raise ValueError("Unsupported fraction case")
    form = {"nom":"f_nom","gen":"f_gen","acc":"f_acc"}[case] if one(n) else "pl_gen"
    den = rewrite.one_top_rewrite(str(d), ordinal_graph_for(form))
    out = number(n,case,"f") + " " + den
    if whole is not None:
        adjective = {"nom":("ціла","цілих"),"acc":("цілу","цілих"),
                     "gen":("цілої","цілих")}[case][0 if one(whole) else 1]
        out = number(whole,case,"f") + " " + adjective + " " + out
    return sign + out


def is_fraction(raw):
    return bool(re.search(r"[/⁄½⅓⅔¼¾⅕⅖⅗⅘⅙⅚⅐⅛⅜⅝⅞⅑⅒]", raw))


def value(raw, u, case="nom", locale=None):
    if is_fraction(raw):
        return fraction_words(raw,case) + " " + u.gen[0]
    sign, whole, frac = parse_number(raw, locale)
    if frac is None:
        return sign + integer(whole,u,case)
    # Preserve the written precision. A shorter decimal remains a formal
    # decimal reading, including for currencies with three minor-unit digits.
    if u.minor and len(frac) == u.precision:
        minor = int(frac)
        return sign + integer(whole,u,case) + " " + integer(minor,units()[u.minor],case)
    return sign + decimal_words(whole,int(frac),len(frac),case) + " " + u.gen[0]


@lru_cache(maxsize=1)
def scales():
    return {alias: r for r in scale_rows() for alias in r["aliases"].split("|")}


GAP = r"[ \u00a0\u202f]"
# A grouped integer may use horizontal spaces; punctuation is decimal unless
# a declared English locale licenses comma grouping.
VULGARS = "½⅓⅔¼¾⅕⅖⅗⅘⅙⅚⅐⅛⅜⅝⅞⅑⅒"
SUPER = "⁰¹²³⁴⁵⁶⁷⁸⁹"
SUB = "₀₁₂₃₄₅₆₇₈₉"
FRACTION = (rf"(?:[0-9]{{1,3}}[ \u00a0\u202f]+[0-9]{{1,4}}/[0-9]{{1,4}}|"
            rf"[{SUPER}]+⁄[{SUB}]+|[0-9]{{1,3}}[{VULGARS}]|[{VULGARS}]|"
            r"[0-9]{1,4}/[0-9]{1,4})")
NUM = (r"[+−-]?(?:" + FRACTION +
       r"|[0-9]{1,3}(?:,[0-9]{3})+(?:\.[0-9]{1,6})?"
       r"|(?:[0-9]{1,3}(?:[ \u00a0\u202f][0-9]{3})+|[0-9]{1,15})"
       r"(?:[.,][0-9]{1,6})?)")
BOUND = r"(?![\w/]|[.,:][0-9])"
START = r"(?<![\w.,/:])"
OP = r"(?:≈|≤|≥|<|>)"
OPERATORS = {"≈":"приблизно ", "≤":"не більше ніж ", "≥":"не менше ніж ",
             "<":"менше ніж ", ">":"більше ніж "}


def _alternation(values):
    return "(?:" + "|".join(re.escape(s) for s in sorted(set(values), key=lambda s: (-len(s),s)) if s) + ")"


@lru_cache(maxsize=1)
def patterns():
    us = units()
    money_alias = {a: u.id for u in MONEY + MINOR for a in u.aliases if a}
    time_alias = {a: u.id for u in us.values() if u.kind == "DURATION" for a in u.aliases}
    ma, ta, scale = _alternation(money_alias), _alternation(time_alias), _alternation(scales())
    money = re.compile(START + r"(?:(?P<op>" + OP + r")[ \u00a0\u202f]*)?(?:" +
        r"(?P<sign>[+−-]?)(?P<pre>" + ma + r")[ \u00a0\u202f]*(?P<pnum>" + NUM + r")" +
        r"|(?P<snum>" + NUM + r")[ \u00a0\u202f]*(?:(?P<scale>" + scale + r")[ \u00a0\u202f]*)?(?P<post>" + ma + r"))" +
        r"(?P<rate>/(?:кг|л|м))?" + BOUND)
    duration = re.compile(START + r"(?:(?P<op>" + OP + r")[ \u00a0\u202f]*)?(?P<num>" + NUM +
                          r")[ \u00a0\u202f]*(?P<unit>" + ta + r")" + BOUND)
    positional = re.compile(START + r"[0-9]{1,12}:[0-9]{2}(?::[0-9]{2}(?:[.,][0-9]{1,6})?)?" + BOUND)
    return money, duration, positional, money_alias, time_alias


@dataclass(frozen=True)
class Atom:
    start: int
    end: int
    kind: str
    raw: str
    unit: str
    op: str = ""
    scale: str = ""
    mode: str = ""
    rate: str = ""


def _extend_dot(text, end):
    # An abbreviation dot inside a compound belongs to the abbreviation.
    if end < len(text) and text[end] == "." and re.match(r"\s*(?:[–0-9]|до\b)", text[end+1:]):
        return end + 1
    return end


def _terminal_dot(text, end):
    # A final abbreviation dot also serves as sentence punctuation. Leave
    # it outside the edit when the sentence ends here.
    if end and text[end - 1] == "." and re.match(
            r"(?:\s*$|\s*[»”\"!?]|\s+[А-ЯІЇЄҐA-Z])",text[end:]):
        return end - 1
    return end


def _atoms(text):
    money, duration, positional, ma, ta = patterns()
    found = []
    for m in money.finditer(text):
        if m["pre"] and m["sign"] and m["pnum"][:1] in "+−-":
            continue
        alias = m["pre"] or m["post"]
        if alias == "¢" and not re.search(r"США|американськ|USD",text,re.I):
            continue
        if alias == "$" and re.search(r"канадськ|австралійськ|сінгапурськ",text,re.I):
            continue
        if alias == "¥" and re.search(r"юан[ьі]|китайськ",text,re.I):
            continue
        raw = (m["sign"] or "") + (m["pnum"] or "") if m["pre"] else m["snum"]
        found.append(Atom(m.start(), _extend_dot(text,m.end()), "MONEY", raw, ma[alias],
                          m["op"] or "", m["scale"] or "", rate=m["rate"] or ""))
    for m in duration.finditer(text):
        if ta[m["unit"]] == "year":
            left = re.split(r"[.!?;\n]",text[max(0,m.start()-120):m.start()])[-1]
            duration_cue = bool(re.search(
                r"\b(?:строк\w*|триваліст\w*|трива\w*|протягом|упродовж)\b",left,re.I))
            # Calendar years and bare «р.» remain ambiguous without a cue.
            if (m["unit"] == "році" or
                    (m["unit"] == "р." and not duration_cue) or
                    (re.fullmatch(r"[1-9][0-9]{3,}",m["num"]) and not duration_cue)):
                continue
        found.append(Atom(m.start(), _extend_dot(text,m.end()), "DURATION", m["num"], ta[m["unit"]], m["op"] or ""))
    for m in positional.finditer(text):
        left,right = local_context(text,m.start(),m.end())
        label = temporal_label(m[0].split(",")[0].split(".")[0],left,right)
        mode = label.split("/")[1] if label and label.startswith("DURATION/") else ""
        previous = next((a for a in reversed(found) if a.mode), None)
        if not mode:
            sentence = re.split(r"[.!?;\n]",text[:m.start()])[-1]
            if re.search(r"\bтриваліст\w*\b",sentence,re.I):
                label = temporal_label(m[0].split(",")[0].split(".")[0],"Тривалість " + left,right)
                mode = label.split("/")[1] if label and label.startswith("DURATION/") else ""
        if not mode and previous and re.fullmatch(r"\s*–\s*",text[previous.end:m.start()]):
            mode = previous.mode
        if mode:
            found.append(Atom(m.start(),m.end(),"DURATION",m[0],"",mode=mode))
    # Prefer the longest match at each position. Ignore overlapping readings.
    result = []
    for atom in sorted(found, key=lambda a:(a.start, -a.end)):
        if not result or atom.start >= result[-1].end:
            result.append(atom)
    return result


_GEN = re.compile(r"(?<![\w-])(?:до|від|після|протягом|упродовж|без|близько|менше|більше|"
                  r"бракує|бракувало|досяг|досягла|досягло)\s+$", re.I)
_LOC = re.compile(r"(?<![\w-])(?:наполяг\w*|зупини\w*|зупиня\w*)\s+на\s+$", re.I)
_ACC = re.compile(r"(?<![\w-])(?:на|за|через|понад|дали|витратили|коштує|коштував|"
                  r"сплатили|заплатили|виділили|виділив|виділила|виділено|наполягаючи\s+на)\s+$", re.I)


_DAT = re.compile(r"(?<![\w-])(?:дорівнює|дорівнював|дорівнювала|відповідає)\s+$",re.I)
_INS = re.compile(r"(?<![\w-])(?:обмежилися|обмежився|обмежилася|задовольнилися)\s+$",re.I)
_COPY = re.compile(r"\b(?:дослівно|без\s+змін|залиш\w*\s+(?:як\s+є|без\s+змін)|"
                   r"не\s+(?:чита\w*|прочита\w*|розшифров\w*))\b",re.I)

def context_case(text, start):
    left = re.split(r"[.!?;\n]",text[max(0,start-100):start])[-1]
    if _LOC.search(left):
        return "loc"
    if _DAT.search(left):
        return "dat"
    if _INS.search(left):
        return "ins"
    if _GEN.search(left):
        return "gen"
    if _ACC.search(left) or re.search(r"(?<![\w-])(?:триватим\w*|трива\w*|займе|займає)\s+$",left,re.I):
        return "acc"
    return "nom"


def positional_value(raw, mode, case):
    fields = raw.split(":")
    names = {"HM":("hour","minute"),"MS":("minute","second"),
             "HMS":("hour","minute","second")}[mode]
    if len(fields) != len(names):
        raise ValueError("Invalid positional duration")
    result = []
    for i, (field, name) in enumerate(zip(fields,names)):
        if i and int(re.split(r"[.,]",field)[0]) > 59:
            raise ValueError("Invalid subordinate duration")
        parts = re.split(r"[.,]",field)
        field = str(int(parts[0])) + ("," + parts[1] if len(parts) == 2 else "")
        result.append(value(field,units()[name],case))
    return " ".join(result)


def scale_value(raw, scale, u, case, locale):
    row = scales()[scale]
    if is_fraction(raw):
        return fraction_words(raw,case) + " " + row["fractional"] + " " + u.gen[1]
    sign,n,frac = parse_number(raw,locale)
    if frac is not None:
        spoken = decimal_words(n,int(frac),len(frac),case)
        scale_noun = row["fractional"]
    else:
        spoken = number(n,case,row["gender"])
        scale_noun = (row["fractional"] if one(n) else row["many"]) if case == "gen" else row[agreement(n)]
    return sign + spoken + " " + scale_noun + " " + u.gen[1]


def render(atom, case, locale):
    if atom.mode:
        return positional_value(atom.raw,atom.mode,case)
    u = units()[atom.unit]
    spoken = scale_value(atom.raw,atom.scale,u,case,locale) if atom.scale else value(atom.raw,u,case,locale)
    return spoken + {"": "", "/кг":" за кілограм", "/л":" за літр", "/м":" за метр"}[atom.rate]


def compatible_parts(a,b):
    if a.kind != b.kind or a.mode or b.mode or a.op or b.op or a.rate or b.rate:
        return False
    if a.kind == "DURATION":
        return units()[a.unit].order < units()[b.unit].order
    return any(u.id == a.unit and u.minor == b.unit for u in MONEY)


def _shared_lower(text, start):
    # An explicit range or en dash can share the unit on the upper bound.
    m = re.search(START + r"(?P<num>" + NUM + r")(?:[ \u00a0\u202f]*–[ \u00a0\u202f]*|[ \u00a0\u202f]+до[ \u00a0\u202f]+)$",
                  text[max(0,start-100):start],re.I)
    return (max(0,start-100)+m.start(), m["num"]) if m else None


def _range_prefix(text, start):
    m = re.search(r"(?<![\w-])від\s+$",text[max(0,start-12):start],re.I)
    return max(0,start-12)+m.start() if m else None


def expressions(text, locale=None):
    atoms = _atoms(text)
    i = 0
    while i < len(atoms):
        first = atoms[i]
        left = [first]
        j = i + 1
        while j < len(atoms) and re.fullmatch(GAP + r"+",text[left[-1].end:atoms[j].start]) and compatible_parts(left[-1],atoms[j]):
            left.append(atoms[j]); j += 1
        right = []
        if j < len(atoms) and atoms[j].kind == first.kind:
            gap = text[left[-1].end:atoms[j].start]
            prefix = _range_prefix(text,first.start)
            if re.fullmatch(r"\s*–\s*",gap) or (prefix is not None and re.fullmatch(r"\s+до\s+",gap,re.I)):
                right = [atoms[j]]
                j += 1
                while j < len(atoms) and re.fullmatch(GAP + r"+",text[right[-1].end:atoms[j].start]) and compatible_parts(right[-1],atoms[j]):
                    right.append(atoms[j]); j += 1
        shared = _shared_lower(text,first.start) if not right else None
        trailing = None
        if not right and len(left) == 1 and not first.mode and not first.op:
            m = re.match(r"[   ]*–[   ]*(?P<num>" + NUM + r")" + BOUND, text[first.end:])
            if m:
                trailing = (first.end + m.end(), m["num"])
        start = first.start
        end = (right or left)[-1].end
        try:
            if right:
                prefix = _range_prefix(text,start)
                start = prefix if prefix is not None else start
                spoken = ("від " + " ".join(render(a,"gen",locale) for a in left)
                          + " до " + " ".join(render(a,"gen",locale) for a in right))
            elif trailing:
                end, upper = trailing
                prefix = _range_prefix(text,start)
                if prefix is not None:
                    start = prefix
                u = units()[first.unit]
                gender = scales()[first.scale]["gender"] if first.scale else u.gender
                sign, n, frac = parse_number(first.raw,locale)
                lower_words = (render(first,"gen",locale) if frac is not None else
                               sign + number(n,"gen",gender))
                spoken = ("від " + lower_words + " до " +
                          render(replace(first,raw=upper),"gen",locale))
            elif shared and len(left) == 1 and not first.op:
                start, lower = shared
                u = units()[first.unit] if not first.mode else units()[{"HM":"hour","MS":"minute","HMS":"hour"}[first.mode]]
                if first.mode:
                    i += 1
                    continue
                prefix = _range_prefix(text,start)
                if prefix is not None:
                    start = prefix
                if is_fraction(lower):
                    lower_words = fraction_words(lower,"gen")
                else:
                    sign,n,frac = parse_number(lower,locale)
                    gender = scales()[first.scale]["gender"] if first.scale else u.gender
                    if frac is not None:
                        lower_words = (render(replace(first,raw=lower),"gen",locale)
                                       if first.kind == "MONEY" else
                                       sign + decimal_words(n,int(frac),len(frac),"gen"))
                    else:
                        lower_words = sign + number(n,"gen",gender)
                        if first.kind == "MONEY" and not first.scale:
                            try:
                                _,_,upper_fraction = parse_number(first.raw,locale)
                            except ValueError:
                                upper_fraction = None
                            if upper_fraction is not None:
                                lower_words = render(replace(first,raw=lower),"gen",locale)
                spoken = "від " + lower_words + " до " + render(first,"gen",locale)
            else:
                case = context_case(text,start)
                spoken = " ".join(render(a,case,locale) for a in left)
                spoken = OPERATORS.get(first.op,"") + spoken
        except (ValueError,KeyError,rewrite.Error):
            i += 1
            continue
        end = _terminal_dot(text,end)
        before,after = local_context(text,start,end)
        if _COPY.search(before + " " + after):
            i = j if right else max(i+1,j)
            continue
        if spoken and not any(a.op for a in (left[1:] + right)):
            yield start,end,first.kind,spoken
        i = j if right else max(i+1,j)


def realize(analysis, selection, protected=(), max_candidates=32, *,
            expression_source=expressions, reason="compound_quantity"):
    """Replace only complete source intervals, retaining all other decisions."""
    verify_protected_selection(analysis,selection,protected)
    text = analysis.text
    alternatives = list(analysis.alternatives)
    by_id = {a.alternative_id:a for a in alternatives}
    next_id = max(by_id,default=-1) + 1
    decisions = list(selection.decisions)
    trace = []
    for start,end,kind,spoken in expression_source(text,analysis.format_locale):
        if intersects(start,end,protected):
            continue
        touched = [d for d in decisions if d.span.start < end and start < d.span.end]
        if not touched:
            continue
        # Never cut through an existing selected edit. Unselected plain text
        # can be split without changing its output.
        if any(d.choice is not None and (d.span.start < start or d.span.end > end) for d in touched):
            continue
        if any(d.choice is not None and not (start <= by_id[d.choice.alternative_id].span.start and
                    by_id[d.choice.alternative_id].span.end <= end) for d in touched):
            continue
        span = Span(start,end,text[start:end],kind,"hypothesis",reason,
                    format_locale=analysis.format_locale)
        alt = Alternative(next_id,span,None,(Candidate(spoken,0.0),),(),reason,False)
        remaining = []
        for d in decisions:
            if d not in touched:
                remaining.append(d); continue
            for a,b in ((d.span.start,min(start,d.span.end)),(max(end,d.span.start),d.span.end)):
                if a < b:
                    s = replace(d.span,start=a,end=b,surface=text[a:b],prefix="",suffix="")
                    remaining.append(replace(d,span=s,status="unclassified",choice=None,evidence=()))
        remaining.append(Decision(span,"selected",reason,Choice(next_id)))
        remaining.sort(key=lambda d:(d.span.start,d.span.end))
        alternatives.append(alt); by_id[next_id] = alt
        decisions = remaining
        trace.append({"start":start,"end":end,"class":kind,"surface":text[start:end],"reading":spoken})
        next_id += 1
    if not trace:
        return analysis,selection,()
    updated = replace(analysis,alternatives=tuple(alternatives))
    result = replace(selection,decisions=tuple(decisions),
                     text=reconstruct(updated,[d.choice for d in decisions if d.choice is not None]))
    verify_protected_selection(updated,result,protected)
    return updated,result,tuple(trace)
