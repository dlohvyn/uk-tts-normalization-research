"""M05B-NUM: bounded source-driven numerical resolution.

Add exact-span ordinal hypotheses only under explicit source evidence.
Other resolutions select existing candidates; no model retraining, new
classifier paths, gold metadata, or inference from slash shape alone.
"""
from dataclasses import replace
import re
from pynini.lib import rewrite

from nemo_text_processing.text_normalization.uk.candidates import Candidate
from nemo_text_processing.text_normalization.uk.contextual_selection import Decision, RuleSelector
from nemo_text_processing.text_normalization.uk.hypothesis_analysis import Alternative
from nemo_text_processing.text_normalization.uk.reconstruction import Choice
from nemo_text_processing.text_normalization.uk.taggers.number_formats import read_number
from .morphology import feature
from .protection import intersects

BARE=re.compile(r"[1-9][0-9]{0,11}")
GROUPED=re.compile(r"[1-9][0-9]{0,2}(?:[ \u00a0\u202f][0-9]{3}){1,3}")
SLASH=re.compile(r"[0-9]{1,2}/[1-9][0-9]?")
EN_ORDINAL=re.compile(r"[1-9][0-9]{0,2}(?:,[0-9]{3})*(?:st|nd|rd|th)|[1-9][0-9]{0,11}(?:st|nd|rd|th)")
FRACTION_LABEL=re.compile(r"(?<!\w)(?:дріб|частка\s+(?:дорівнює|становить))\s*[:=]?\s*$",re.I)
DATE_CUE=re.compile(r"\b(?:дата|датою|число|місяць|календар|до|після|від)\b",re.I)
NEGATION=re.compile(r"\b(?:не|або|чи)\b",re.I)
PARTITIVE=re.compile(r"(?<!\w)(?:відрізали|відрізав|відрізала|відміряли|відміряв|відміряла|"
                     r"використали|використав|використала|витратили|витратив|витратила)\s+$",re.I)
QUANTITY_PREDICATE=re.compile(r"(?<!\w)(?:становив|становила|становило|становили|становить|становлять|дорівнює|дорівнюють)\s+$",re.I)
FLOOR_LEFT=re.compile(r"(?<!\w)(?:на|у|в)\s+$",re.I)
FLOOR_RIGHT=re.compile(r"^\s+(?:поверсі|ярусі)\b",re.I)
RANK_LEFT=re.compile(r"(?<!\w)(?:у|в)\s+черзі\s+(він|вона)\s+(?:був|була|став|стала)\s+$",re.I)
RANK_RIGHT=re.compile(r"^\s+серед\s+\w+",re.I)


COUNT_LABEL = re.compile(
    r"(?<![\w-])(?:(?:ціле\s+)?число|значення|кількість(?:\s+[а-яіїєґ’ʼ'-]+){0,4})"
    r"\s*[:=—–]\s*$", re.I
)
NON_COUNT = re.compile(
    r"\b(?:код\w*|номер\w*|цифр\w*|парол\w*|ідентифікатор\w*|дослівно|"
    r"залиш\w*|зберег\w*|без\s+змін|порядков\w*)\b", re.I
)
COUNT_VALUE = re.compile(r"0|[1-9][0-9]{0,14}|[1-9][0-9]{0,2}(?:[ \u00a0\u202f][0-9]{3}){1,4}")


def declared_count(left, right, surface):
    """Only a standalone integer field. Exclude identifier and copy instructions."""
    return (COUNT_VALUE.fullmatch(surface)
            and COUNT_LABEL.search(left)
            and not right.strip()
            and not re.search(r"\d", left)
            and not NON_COUNT.search(left))


def local_context(text,span):
    left=re.split(r"[.!?;\n]",text[max(0,span.start-128):span.start])[-1]
    right=re.split(r"[.!?;\n]",text[span.end:span.end+128])[0]
    return left,right


def adjacent_noun(text,end,tokens):
    matches=[t for t in tokens if t.start>end and t.upos=="NOUN"
             and t.start<t.end<=len(text) and text[t.start:t.end]==t.text
             and re.fullmatch(r"[ \u00a0\u202f]+",text[end:t.start])]
    return matches[0] if len(matches)==1 else None


def ordinal_form(noun):
    case=feature(noun,"case")
    gender=feature(noun,"gender")
    if noun.feats.get("Number")!="Sing" or not case or not gender:
        return None
    if gender=="m" and case=="acc":
        animacy=feature(noun,"animacy")
        if animacy is None:
            return None
        if animacy=="animate":
            return "m_acc_animate"
    return gender+"_"+case


def proposals(analysis,parse,protected=(),max_candidates=32):
    """Return augmented analysis, exact-span choice overrides, trace.

    Existing explicit rule constraints, unknown/guarded spans and
    candidate truncation take precedence. No new source boundaries.
    """
    primary=next(p for p in analysis.paths if p.primary)
    by_span={}
    for alt in analysis.alternatives:
        by_span.setdefault((alt.span.start,alt.span.end),[]).append(alt)
    from nemo_text_processing.text_normalization.uk.contextual_selection import SelectionContext
    alternatives=list(analysis.alternatives)
    next_id=max((a.alternative_id for a in alternatives),default=-1)+1
    choices={}
    trace=[]
    rule=RuleSelector()
    for s in primary.spans:
        key=(s.start,s.end)
        if s.semiotic_class is None or intersects(*key,protected):
            continue
        alts=by_span.get(key,[])
        if not alts or any(a.candidate_limit_reached for a in alts):
            continue
        if any(a.span.surface!=s.surface for a in alts) or analysis.text[s.start:s.end]!=s.surface:
            continue
        base=rule.choose(SelectionContext(analysis.text,s,tuple(alts),primary.path_id))
        if base.evidence or base.reason in ("conflicting_context_evidence","requested_interpretation_unavailable",
                                            "unclassified_without_context","nonprimary_without_context"):
            continue
        left,right=local_context(analysis.text,s)
        if NEGATION.search(left) or NEGATION.search(right):
            continue
        raw=s.surface
        label=form=reading=reason=None
        locale=s.format_locale or analysis.format_locale or "uk-UA"
        try:
            # A grouped English integer can also parse as a Ukrainian
            # decimal, and a decimal with a point as a calendar date.
            localized = [a for a in alts if a.span.field == "localized"
                         and a.span.semiotic_class in ("CARDINAL", "DECIMAL")]
            if localized and locale in ("en-US", "en-GB") and base.reason == "ambiguous_interpretation":
                readings = {(a.span.semiotic_class, c.text) for a in localized
                            for c in a.candidates if c.cost == 0}
                if len(readings) != 1:
                    continue
                label, reading = readings.pop()
                reason = "localized_number_format"
            elif s.semiotic_class == "CARDINAL" and declared_count(left, right, raw):
                # Use the primary grammar's default form only for a unique
                # zero-cost reading. Other paths can split grouped numbers.
                readings = {c.text for a in alts
                            if a.span.semiotic_class == "CARDINAL" and primary.path_id in a.path_ids
                            for c in a.candidates if c.cost == 0}
                if len(readings) != 1:
                    continue
                reading = readings.pop()
                label, reason = "CARDINAL", "declared_count"
            elif SLASH.fullmatch(raw) and s.semiotic_class in ("DATE","FRACTION"):
                if DATE_CUE.search(left) or DATE_CUE.search(right):
                    continue
                if FRACTION_LABEL.search(left):
                    label,reason="FRACTION","explicit_fraction_declaration"
                elif PARTITIVE.search(left):
                    noun=adjacent_noun(analysis.text,s.end,parse())
                    if noun and noun.feats.get("Case")=="Gen" and noun.feats.get("Number")=="Sing":
                        label,reason="FRACTION","partitive_verb_genitive_noun"
                if label:
                    # Only unique lowest-cost existing readings. Never
                    # compare costs across different grammar relations.
                    group=[a for a in alts if a.span.semiotic_class==label]
                    if not group or len({c.text for a in group for c in a.candidates})>max_candidates:
                        continue
                    winners={}
                    for a in group:
                        if not a.candidates:
                            continue
                        lowest=min(c.cost for c in a.candidates)
                        for i,c in enumerate(a.candidates):
                            if c.cost==lowest:
                                winners.setdefault(c.text,Choice(a.alternative_id,i))
                    if len(winners)!=1:
                        continue
                    reading,choice=next(iter(winners.items()))
            elif GROUPED.fullmatch(raw) and s.semiotic_class in ("CARDINAL","DIGIT") and QUANTITY_PREDICATE.search(left):
                noun=adjacent_noun(analysis.text,s.end,parse())
                if not noun or noun.feats.get("Case")!="Gen" or noun.feats.get("Number")!="Plur":
                    continue
                # Supported predicate + genitive plural count context only.
                label,reason="CARDINAL","grouped_quantity_predicate"
                reading=read_number(raw,kind="cardinal",format_locale="uk-UA")
                choice=None
            elif BARE.fullmatch(raw) and s.semiotic_class in ("CARDINAL","DIGIT","ORDINAL"):
                rank=RANK_LEFT.search(left)
                if FLOOR_LEFT.search(left) and FLOOR_RIGHT.search(right):
                    form,reason="m_loc","ordinal_location_index"
                elif rank and RANK_RIGHT.search(right):
                    pronoun=rank[1].casefold()
                    form,reason=("f_ins" if pronoun=="вона" else "m_ins"),"ordinal_queue_rank"
                    verb=rank.group(0).casefold().split()[-1]
                    if (pronoun=="вона")!=(verb in ("була","стала")):
                        continue
                if form:
                    label="ORDINAL"
                    reading=read_number(raw,kind="ordinal",form=form)
                    choice=None
            elif (s.semiotic_class=="ORDINAL" and locale in ("en-US","en-GB")
                  and EN_ORDINAL.fullmatch(raw)):
                noun=adjacent_noun(analysis.text,s.end,parse())
                form=ordinal_form(noun) if noun else None
                if form:
                    label,reason="ORDINAL","localized_ordinal_noun_agreement"
                    reading=read_number(raw,kind="ordinal",form=form,format_locale=locale)
                    choice=None
        except (ValueError,RuntimeError,rewrite.Error):
            # Provider/grammar uncertainty cannot authorize new edits.
            continue
        if not label or not reading:
            continue
        if label!="FRACTION":
            choice=next((Choice(a.alternative_id,i) for a in alts
                         if a.span.semiotic_class==label
                         for i,c in enumerate(a.candidates) if c.text==reading),None)
        generated=False
        if choice is None:
            # The only new relation in this experiment is a feature-
            # conditioned ordinal. Never synthesize a missing cardinal
            # or fraction verbalization or bypass a candidate budget.
            if label!="ORDINAL" or not form or len({c.text for a in alts for c in a.candidates})>=max_candidates:
                continue
            alt=Alternative(next_id,replace(s,semiotic_class="ORDINAL",status="hypothesis",field="contextual_ordinal"),
                            None,(Candidate(reading,0.0),),(),"numeric_context_realization",False)
            alternatives.append(alt)
            choice=Choice(next_id)
            next_id+=1
            generated=True
        choices[key]=choice
        trace.append({"start":s.start,"end":s.end,"surface":raw,"class":label,
                      "form":form,"reason":reason,"reading":reading,"generated":generated,
                      "alternative_id":choice.alternative_id})
    return replace(analysis,alternatives=tuple(alternatives)) if trace else analysis,choices,tuple(trace)


class NumericSelector:
    """Closed-set override wrapper; all other spans use original selector."""
    def __init__(self,delegate,choices,trace):
        self.delegate=delegate
        self.choices=choices
        self.evidence={(t["start"],t["end"]):t for t in trace}

    def choose(self,context):
        key=(context.span.start,context.span.end)
        choice=self.choices.get(key)
        if choice is None:
            return self.delegate.choose(context)
        evidence=self.evidence[key]
        self.delegate.trace.append({"start":key[0],"end":key[1],"surface":context.span.surface,
             "masked_rows":0,"reason":evidence["reason"],"semantic_source":"numeric_context",
             "semantic_label":evidence["class"]})
        return Decision(context.span,"selected",evidence["reason"],choice)
