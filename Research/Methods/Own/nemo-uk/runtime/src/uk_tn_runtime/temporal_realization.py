"""Feature-conditioned realization of already selected temporal spans.

Experimental narrow scope: numeric and textual calendar dates, H24 hour:minute,
single written duration quantities in explicit genitive context.
No class or boundary change, no zero-field deletion, no value repair.
"""
from dataclasses import replace
from datetime import date
from functools import lru_cache
import re

import pynini
from pynini.lib import rewrite
from nemo_text_processing.text_normalization.uk.candidates import Candidate
from nemo_text_processing.text_normalization.uk.reconstruction import Choice,reconstruct
from nemo_text_processing.text_normalization.uk.taggers.ordinal import ordinal_graph
from nemo_text_processing.text_normalization.uk.taggers.cardinal import cardinal_graph
from nemo_text_processing.text_normalization.uk.taggers.duration_extended import extended_duration_rows
from nemo_text_processing.text_normalization.uk.date_routing import canonical_iso
from nemo_text_processing.text_normalization.uk.taggers.date_extended import calendar_rows
from .protection import intersects,verify_protected_selection

_GENITIVE=re.compile(r"(?<![\w-])(?:після|до|від|без|близько|менше|більше|протягом|упродовж|замість)\s+$",re.I)
# Limited event-time predicate inventory; not a general syntactic parser.
_DATE_EVENT = re.compile(
    r"(?<![\w-])(?:з|відбудеться|відбудуться|відбувся|відбулася|відбулося|відбулися|"
    r"вийшов|вийшла|вийшло|вийшли|почався|почалася|почалося|почнеться|починається|"
    r"завершився|завершилася|завершилося|відкрили|підписали|отримали|закрили|"
    r"надійшов|вирушить|завершили|уклали|відкрилася|оприлюднили|розпочався|"
    r"набув чинності|стартує|надійшли у продаж|вилетить|зроблено)\s+$", re.I
)
_TIME_LOC=re.compile(r"(?<![\w-])(?:о|об)\s+$",re.I)
_TIME_ACC=re.compile(r"(?<![\w-])(?:показує|показують|показував|показувала|показало|показали)\s+$",re.I)


@lru_cache(maxsize=16)
def _graph(kind,form,gender=None):
    if kind=="ordinal":
        return ordinal_graph(form)
    return cardinal_graph(form,gender,"inanimate")


def _read(kind,value,form,gender=None):
    return rewrite.one_top_rewrite(pynini.accep(str(value)),_graph(kind,form,gender))


def _replace_prefix(spoken,old,new):
    # Modify only the explicitly derived original morphological component.
    if spoken.startswith(old+" "):
        return new+spoken[len(old):]
    return None


def _calendar_day(raw):
    numeric = re.fullmatch(r"([0-9]{1,2})\.([0-9]{1,2})\.([1-9][0-9]{3})", canonical_iso(raw))
    if numeric:
        day, month, year = map(int, numeric.groups())
        return date(year, month, day).day

    textual = re.fullmatch(
        r"([0-9]{1,2})\s+([а-яіїєґ]+\.?)(?:\s+([1-9][0-9]{3})(?:\s+року)?)?", raw
    )
    if textual:
        for row in calendar_rows():
            if textual[2] in (row["genitive"], row["abbreviation"]):
                # A yearless February can include the 29th.
                year = int(textual[3]) if textual[3] else 2000
                return date(year, int(row["month"]), int(textual[1])).day
    return None


def realize(text,alt,spoken):
    s=alt.span
    if text[s.start:s.end]!=s.surface:
        raise ValueError("Temporal source mismatch")
    left=re.split(r"[.!?;\n]",text[max(0,s.start-128):s.start])[-1]
    raw=s.surface
    if s.semiotic_class=="DATE":
        if not (_GENITIVE.search(left) or _DATE_EVENT.search(left)):
            return None
        day = _calendar_day(raw)
        if day is None:
            return None
        old=_read("ordinal",day,"n_nom")
        new=_read("ordinal",day,"n_gen")
        value=_replace_prefix(spoken,old,new)
        return (value,"date_day_genitive") if value else None
    if s.semiotic_class=="TIME":
        m=re.fullmatch(r"([0-9]{1,2}):([0-9]{2})",raw)
        if not m:
            return None
        hour,minute=map(int,m.groups())
        if not 0<=hour<=23 or not 0<=minute<=59:
            return None
        if _TIME_LOC.search(left):
            form,unit,zero,reason="f_loc","годині","нульовій","time_hour_locative"
        elif _TIME_ACC.search(left):
            form,unit,zero,reason="f_acc","годину","нульову","time_hour_accusative"
        else:
            return None
        old=(_read("ordinal",hour,"f_nom") if hour else "нульова")+" година"
        new=(_read("ordinal",hour,form) if hour else zero)+" "+unit
        value=_replace_prefix(spoken,old,new)
        return (value,reason) if value else None
    if s.semiotic_class=="DURATION":
        m=re.fullmatch(r"([1-9][0-9]{0,11})[ \u00a0\u202f]+([А-Яа-яІіЇїЄєҐґ]+)",raw)
        if not m or not _GENITIVE.search(left):
            return None
        number,unit=m.groups()
        n=int(number)
        # Match only complete, already written genitive unit forms from
        # the existing registry. Do not infer omitted/abbreviated units.
        for row in extended_duration_rows():
            singular=n%10==1 and n%100!=11
            gen=row["fractional"] if singular else row["many"]
            if unit!=gen or unit not in row["aliases"].split("|"):
                continue
            value=_read("cardinal",n,"gen",row["gender"])+" "+unit
            return value,"duration_written_unit_genitive"
    return None


def realize_selection(analysis,selection,protected=(),max_candidates=32,*,realizer=realize,decision_reason="temporal_context_realization"):
    """Keep semantic decisions and source intervals fixed.

    Record new feature-conditioned output as an additional candidate of the
    selected relation, then reconstruct using the same original offsets.
    Pre-selection candidate inventory remains separately available to callers.
    """
    alternatives=list(analysis.alternatives)
    positions={a.alternative_id:i for i,a in enumerate(alternatives)}
    decisions=[]
    trace=[]
    for d in selection.decisions:
        if d.choice is None:
            decisions.append(d)
            continue
        i=positions[d.choice.alternative_id]
        alt=alternatives[i]
        if intersects(alt.span.start,alt.span.end,protected) or alt.candidate_limit_reached:
            decisions.append(d)
            continue
        old=alt.candidates[d.choice.candidate_index]
        try:
            proposed=realizer(analysis.text,alt,old.text)
        except (ValueError,rewrite.Error):
            proposed=None
        if not proposed or proposed[0]==old.text:
            decisions.append(d)
            continue
        value,reason=proposed
        index=next((j for j,c in enumerate(alt.candidates) if c.text==value),None)
        if index is None:
            if len(alt.candidates)>=max_candidates:
                decisions.append(d)
                continue
            index=len(alt.candidates)
            # Cost is inherited for bookkeeping only, not a comparable
            # ranking probability or a changed WFST classifier weight.
            alternatives[i]=replace(alt,candidates=alt.candidates+(Candidate(value,old.cost),))
        decisions.append(replace(d,choice=Choice(alt.alternative_id,index),
                                 reason=decision_reason))
        trace.append({"start":alt.span.start,"end":alt.span.end,
                      "class":alt.span.semiotic_class,"reason":reason,
                      "previous_reason":d.reason,"before":old.text,"after":value})
    if not trace:
        return analysis,selection,()
    updated=replace(analysis,alternatives=tuple(alternatives))
    selection=replace(selection,decisions=tuple(decisions),
                      text=reconstruct(updated,[d.choice for d in decisions if d.choice is not None]))
    verify_protected_selection(updated,selection,protected)
    return updated,selection,tuple(trace)
