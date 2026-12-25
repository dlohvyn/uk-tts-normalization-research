"""Opt-in grammatical realization for existing selected quantity/date spans.

Scope is intentionally bounded. Source components and existing lexicons
determine the values; the previous candidate must match the expected
base realization. No spelling repair, unit conversion or classification.
"""
import re
from datetime import date
from .temporal_realization import _read, _replace_prefix, _GENITIVE
from nemo_text_processing.text_normalization.uk.taggers.decimal import _denominators
from nemo_text_processing.text_normalization.uk.taggers.measure_composite import extended_measure_rows
from nemo_text_processing.text_normalization.uk.taggers.money import currency_rows
from nemo_text_processing.text_normalization.uk.taggers.money_units import strict_aliases, minor_aliases
from nemo_text_processing.text_normalization.uk.taggers.quantity import read_rows

GAP=r"[ \u00a0\u202f]+"
INTEGER=r"(?:0|[1-9][0-9]{0,11})"
GEN_PRED=re.compile(r"(?<![\w-])(?:бракує|бракувало|не\s+вистачає|не\s+вистачало|досяг|досягла|досягло|досягли|досягне|досягнуть)\s+$",re.I)
PAY_PRED=re.compile(r"(?<![\w-])(?:заплатив|заплатила|заплатили|сплатив|сплатила|сплатили|витратив|витратила|витратили)\s+$",re.I)
DATE_PRED=re.compile(r"(?<![\w-])(?:підписав|підписала|підписали|зареєстрував|зареєструвала|зареєстрували|"
                     r"опублікував|опублікувала|опублікували|відбудеться|відбувся|відбулася|відбулися)\s+$",re.I)
CONFLICT=re.compile(r"\b(?:або|чи)\b",re.I)


def one(n):
    return n%10==1 and n%100!=11


def agreement(n):
    return "one" if one(n) else "few" if n%10 in (2,3,4) and n%100 not in (12,13,14) else "many"


def number(n,case,gender):
    return _read("cardinal",n,case,gender)


def decimal_gen(raw,spoken):
    m=re.fullmatch(r"("+INTEGER+r"),([0-9]{1,6})",raw)
    if not m:
        return None
    whole,frac=int(m[1]),int(m[2])
    singular,plural=_denominators()[len(m[2])]
    noun="ціла" if one(whole) else "цілих"
    den=singular if one(frac) else plural
    start=number(whole,"nom","f")+" "+noun
    end=number(frac,"nom","f")+" "+den
    connectors=(" і "," й "," ")
    connector=next((c for c in connectors if spoken==start+c+end),None)
    if connector is None:
        return None
    # The registered plural denominator is already genitive. Singular
    # feminine adjectival denominators have the regular -а -> -ої form.
    if one(frac):
        if not den.endswith("а"):
            return None
        den=den[:-1]+"ої"
    return (number(whole,"gen","f")+" "+("цілої" if one(whole) else "цілих")
            +connector+number(frac,"gen","f")+" "+den)


def measure_gen(raw,spoken):
    m=re.fullmatch(r"("+INTEGER+r")"+GAP+r"(.+)",raw)
    if not m:
        return None
    n=int(m[1])
    # Only registered symbolic aliases, not arbitrary inflected words.
    rows=[r for r in extended_measure_rows() if m[2] in r["aliases"].split("|")]
    if len(rows)!=1:
        return None
    row=rows[0]
    if spoken!=number(n,"nom",row["gender"])+" "+row[agreement(n)]:
        return None
    return number(n,"gen",row["gender"])+" "+row["fractional" if one(n) else "many"]


def money_acc(raw,spoken):
    # UAH explicit major/minor units only. A generic currency inflector
    # must supply its own verified accusative noun inventory.
    m=re.fullmatch(r"("+INTEGER+r")"+GAP+r"([^ \u00a0\u202f]+)"+GAP+
                   r"([0-9]{1,2})"+GAP+r"([^ \u00a0\u202f]+)",raw)
    if not m or int(m[3])>99:
        return None
    row=next(r for r in currency_rows() if r["id"]=="UAH")
    if m[2] not in strict_aliases(row,"suffix") or m[4] not in minor_aliases(row):
        return None
    major,minor=int(m[1]),int(m[3])
    def component(n,prefix,case):
        noun=row[prefix+agreement(n)]
        if case=="acc" and one(n):
            # Explicit lexical accusative singular of the two UAH units.
            noun={"гривня":"гривню","копійка":"копійку"}.get(noun)
            if noun is None:
                raise ValueError("Unsupported accusative currency noun")
        return number(n,case,row[prefix+"gender"])+" "+noun
    base_a,base_b=component(major,"major_","nom"),component(minor,"minor_","nom")
    connector=next((c for c in (" "," і "," й ") if spoken==base_a+c+base_b),None)
    if connector is None:
        return None
    return component(major,"major_","acc")+connector+component(minor,"minor_","acc")


def textual_date_gen(raw,spoken):
    m=re.fullmatch(r"([0-9]{1,2})"+GAP+r"([а-яіїєґ]+)"+GAP+r"([1-9][0-9]{3})(?:"+GAP+r"року)?",raw)
    if not m:
        return None
    months={r["genitive"]:int(r["month"]) for r in read_rows("months.tsv")}
    if m[2] not in months:
        return None
    day,year=int(m[1]),int(m[3])
    date(year,months[m[2]],day)
    old=_read("ordinal",day,"n_nom")
    new=_read("ordinal",day,"n_gen")
    expected=old+" "+m[2]+" "+_read("ordinal",year,"m_gen")+" року"
    if spoken!=expected:
        return None
    return _replace_prefix(spoken,old,new)


def realize(text,alt,spoken):
    s=alt.span
    if text[s.start:s.end]!=s.surface:
        raise ValueError("Quantity source mismatch")
    left=re.split(r"[.!?;\n]",text[max(0,s.start-128):s.start])[-1]
    if CONFLICT.search(left):
        return None
    raw=s.surface
    gen=bool(_GENITIVE.search(left) or GEN_PRED.search(left))
    proposed=None
    reason=None
    if s.semiotic_class=="DECIMAL" and gen:
        proposed,reason=decimal_gen(raw,spoken),"decimal_genitive"
    elif s.semiotic_class=="MEASURE" and gen:
        proposed,reason=measure_gen(raw,spoken),"measure_genitive"
    elif s.semiotic_class=="MONEY" and PAY_PRED.search(left):
        proposed,reason=money_acc(raw,spoken),"money_accusative"
    elif s.semiotic_class=="DATE" and (gen or DATE_PRED.search(left)):
        proposed,reason=textual_date_gen(raw,spoken),"textual_date_genitive"
    return (proposed,reason) if proposed else None


def realize_standard(text, alt, spoken):
    """Apply the standard decimal convention after grammatical inflection."""
    proposal = realize(text, alt, spoken)
    if alt.span.semiotic_class not in {"DECIMAL", "MEASURE", "MONEY", "DURATION"}:
        return proposal
    reading = proposal[0] if proposal else spoken
    standard = re.sub(r"\b(ціла|цілої|цілих) [ій] ", r"\1 ", reading)
    if standard == reading:
        return proposal
    return standard, proposal[1] if proposal else "decimal_without_conjunction"
