"""M04A: lossless composition of selected CARDINAL + written duration unit.

This is a post-selection structural refinement, not a raw WFST classifier
change or a joint decoder. Only already correct feature-conditioned
numeral forms qualify; the spoken sentence must remain identical.
"""
from dataclasses import replace
import re

from pynini.lib import rewrite
from nemo_text_processing.text_normalization.uk.candidates import Candidate
from nemo_text_processing.text_normalization.uk.contracts import Span
from nemo_text_processing.text_normalization.uk.hypothesis_analysis import Alternative
from nemo_text_processing.text_normalization.uk.reconstruction import Choice, reconstruct
from .protection import intersects, verify_protected_selection
from .temporal_realization import _read

# Closed vocabulary of unambiguous oblique plural temporal unit forms.
# Tuple: unit identity, gender, dative, instrumental, locative.
UNITS = (
    ("year","m","рокам","роками","роках"),
    ("month","m","місяцям","місяцями","місяцях"),
    ("week","m","тижням","тижнями","тижнях"),
    ("day","m","дням","днями","днях"),
    ("hour","f","годинам","годинами","годинах"),
    ("minute","f","хвилинам","хвилинами","хвилинах"),
    ("second","f","секундам","секундами","секундах"),
    ("millisecond","f","мілісекундам","мілісекундами","мілісекундах"),
)
FORMS = {word:(unit,gender,case)
         for unit,gender,*words in UNITS
         for case,word in zip(("dat","ins","loc"),words)}
PLAIN_UNIT = re.compile(r"([а-яіїєґ]+)([.,;:!?…»”)\]]*)")


def compose_selection(analysis, selection, protected=()):
    """Add composed decisions with original-source offsets and provenance.

    Retain the original classifier paths and their scores untouched.
    A composition has no classifier path ID or inferred classifier cost.
    Never consume a second selected decision, any lock, or unmatched text.
    """
    verify_protected_selection(analysis,selection,protected)
    by_id={a.alternative_id:a for a in analysis.alternatives}
    alternatives=list(analysis.alternatives)
    next_id=max(by_id,default=-1)+1
    decisions=list(selection.decisions)
    result=[]
    trace=[]
    i=0
    while i<len(decisions):
        d=decisions[i]
        if d.choice is None or i+1==len(decisions):
            result.append(d)
            i+=1
            continue
        a=by_id[d.choice.alternative_id]
        following=decisions[i+1]
        s=a.span
        t=following.span
        # Respect the chosen relation, not the classifier's preferred label.
        if (s.semiotic_class!="CARDINAL" or d.span.start!=s.start or d.span.end!=s.end
                or following.choice is not None or following.status!="unclassified"
                or t.semiotic_class is not None or s.suffix or t.prefix or t.suffix
                or not re.fullmatch(r"[1-9][0-9]{0,11}",s.surface)
                or not s.end<t.start
                or not re.fullmatch(r"[ \u00a0\u202f]+",analysis.text[s.end:t.start])):
            result.append(d)
            i+=1
            continue
        match=PLAIN_UNIT.fullmatch(t.surface)
        value=int(s.surface)
        # Only unambiguous plural quantities; singular/compound-final-one
        # contexts require a separate reviewed agreement policy.
        if not match or match[1] not in FORMS or value%10==1 and value%100!=11:
            result.append(d)
            i+=1
            continue
        unit,gender,case=FORMS[match[1]]
        end=t.start+len(match[1])
        if intersects(s.start,end,protected):
            result.append(d)
            i+=1
            continue
        raw=analysis.text[s.start:end]
        if raw!=s.surface+analysis.text[s.end:t.start]+match[1]:
            raise ValueError("Composition source mismatch")
        old=a.candidates[d.choice.candidate_index]
        try:
            expected=_read("cardinal",value,case,gender)
        except (ValueError,rewrite.Error):
            expected=None
        if old.text!=expected:
            result.append(d)
            i+=1
            continue
        # Preserve the exact original gap: a structural improvement, not
        # a new whitespace or punctuation normalization policy.
        spoken=old.text+analysis.text[s.end:end]
        span=Span(s.start,end,raw,"DURATION","classified","composed",
                  prefix=s.prefix,format_locale=s.format_locale)
        alt=Alternative(next_id,replace(span,status="hypothesis"),None,
                        (Candidate(spoken,old.cost),),(),"duration_unit_composition",False)
        alternatives.append(alt)
        result.append(replace(d,span=span,choice=Choice(next_id),
                              reason="duration_unit_composition"))
        if end<t.end:
            # The plain token may include sentence punctuation, which is
            # not part of the composed span and remains unclassified.
            remainder=replace(t,start=end,surface=analysis.text[end:t.end])
            result.append(replace(following,span=remainder))
        trace.append({"start":s.start,"end":end,"class":"DURATION","unit":unit,
                      "case":case,"gender":gender,"source_alternative_id":a.alternative_id,
                      "composed_alternative_id":next_id,
                      "components":[{"start":s.start,"end":s.end,"role":"VALUE"},
                                    {"start":t.start,"end":end,"role":"UNIT"}]})
        next_id+=1
        i+=2
    if not trace:
        return analysis,selection,()
    updated=replace(analysis,alternatives=tuple(alternatives))
    output=reconstruct(updated,[d.choice for d in result if d.choice is not None])
    if output!=selection.text:
        raise ValueError("Structural composition changed spoken output")
    composed=replace(selection,text=output,decisions=tuple(result))
    verify_protected_selection(updated,composed,protected)
    return updated,composed,tuple(trace)
