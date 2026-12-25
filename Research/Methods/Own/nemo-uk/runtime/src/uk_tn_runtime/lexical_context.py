"""M05B-LEX: bounded registry-backed lexical refinements.

Post-selection only. Keep original classifier paths immutable. Recover
unique sentence-initial graphic abbreviation expansions, resolve a
closed set of ambiguous readings by local grammatical evidence or
explicit symbol mention, and separate a terminal letter from its dot.
No arbitrary word expansion, remote provider, or model training.
"""
from dataclasses import replace
from functools import lru_cache
import re

from nemo_text_processing.text_normalization.uk.candidates import Candidate
from nemo_text_processing.text_normalization.uk.contracts import Span
from nemo_text_processing.text_normalization.uk.contextual_selection import Decision
from nemo_text_processing.text_normalization.uk.hypothesis_analysis import Alternative
from nemo_text_processing.text_normalization.uk.reconstruction import Choice,reconstruct
from nemo_text_processing.text_normalization.uk.taggers.lexical_registry import rows
from .protection import intersects,verify_protected_selection

LEXICAL_CLASSES=("ABBREVIATION","LETTERS","SYMBOL")
SYMBOL_MENTION=re.compile(r"(?<!\w)(?:знак|символ|позначка)\s+$",re.I)
LETTER_LABEL=re.compile(r"(?<!\w)(?:літеру|букву|літера|буква)\s+$",re.I)
LETTER_VERB=re.compile(r"(?<!\w)(?:прочитати|назвати|вимовити)\s+$",re.I)
EXERCISE=re.compile(r"\b(?:вправ[аіи]|завданн[іяю]|абетк[аиі])\b",re.I)
CONFLICT=re.compile(r"\b(?:або|чи|не)\b",re.I)


@lru_cache(maxsize=1)
def registries():
    abbreviations={}
    for name in ("abbreviations.tsv","abbreviations_extended.tsv"):
        for row in rows(name):
            abbreviations.setdefault(row["surface"],[]).append(row)
    symbols={}
    for name in ("symbols.tsv","symbols_extended.tsv"):
        for row in rows(name):
            symbols.setdefault(row["surface"],[]).append(row)
    alphabet={r["letter"]:r["spoken"] for r in rows("alphabet.tsv") if r["script"]=="uk"}
    return abbreviations,symbols,alphabet


def initial_expansion(text,s,abbreviations):
    """Only whole titlecase graphic tokens at the beginning of a sentence."""
    raw=s.surface
    if (not re.fullmatch(r"[А-ЯІЇЄҐ](?:[а-яіїєґ]*-[а-яіїєґ]+|[а-яіїєґ]+\.)",raw)
            or text[:s.start].strip(" \t\u00a0\u202f«“„\"(")
            or not text[s.end:].strip()
            or not text[s.end:s.end+1].isspace()):
        return None
    entries=abbreviations.get(raw[0].lower()+raw[1:],[])
    if not entries or any(r["mode"]!="EXPAND" for r in entries):
        return None
    readings={r["spoken"] for r in entries}
    if len(readings)!=1:
        return None
    reading=next(iter(readings))
    return reading[0].upper()+reading[1:]


def subject_agreement(text,s,reading,parse):
    """Check a substituted candidate against an adjacent agreeing predicate.

    Require a nominative singular common noun with explicit nsubj relation,
    and a following predicate bearing matching singular gender features.
    Fail closed on uncertain alignment, syncretism or parsing failure.
    """
    if not re.fullmatch(r"[А-Яа-яІіЇїЄєҐґ’'-]+",reading):
        return False
    expanded=text[:s.start]+reading+text[s.end:]
    end=s.start+len(reading)
    tokens=parse(expanded)
    found=[t for t in tokens if t.start<end and s.start<t.end]
    if len(found)!=1:
        return False
    token=found[0]
    if ((token.start,token.end,token.text)!=(s.start,end,reading)
            or token.upos!="NOUN" or token.deprel!="nsubj"
            or token.feats.get("Case")!="Nom" or token.feats.get("Number")!="Sing"):
        return False
    gender=token.feats.get("Gender")
    if gender not in ("Masc","Fem","Neut"):
        return False
    heads=[t for t in tokens if t.id==token.head]
    if len(heads)!=1:
        return False
    head=heads[0]
    return (head.upos in ("VERB","AUX","ADJ") and end<head.start<head.end<=len(expanded)
            and expanded[head.start:head.end]==head.text
            and expanded[end:head.start].isspace()
            and head.feats.get("Gender")==gender and head.feats.get("Number")=="Sing")


def refine(analysis,selection,parse,protected=(),max_candidates=32,max_parse_calls=16):
    verify_protected_selection(analysis,selection,protected)
    abbreviations,symbols,alphabet=registries()
    alternatives=list(analysis.alternatives)
    by_id={a.alternative_id:a for a in alternatives}
    next_id=max(by_id,default=-1)+1
    result=[]
    trace=[]
    parse_cache={}
    def bounded_parse(text):
        if text not in parse_cache:
            if len(parse_cache)>=max_parse_calls:
                raise ValueError("Lexical parse budget exhausted")
            # Cache failures too so repeated failures cannot evade budget.
            parse_cache[text]=None
            parse_cache[text]=parse(text)
        if parse_cache[text] is None:
            raise ValueError("Lexical parse unavailable")
        return parse_cache[text]

    for d in selection.decisions:
        s=d.span
        if intersects(s.start,s.end,protected) or analysis.text[s.start:s.end]!=s.surface:
            result.append(d)
            continue
        exact=[a for a in analysis.alternatives
               if (a.span.start,a.span.end,a.span.surface)==(s.start,s.end,s.surface)]
        if any(a.candidate_limit_reached for a in exact):
            result.append(d)
            continue
        left=re.split(r"[.!?;\n]",analysis.text[max(0,s.start-128):s.start])[-1]
        right=re.split(r"[.!?;\n]",analysis.text[s.end:s.end+128])[0]
        choice=None
        new_span=s
        reading=reason=None
        generated=False
        tail=None
        if d.choice is None and d.status=="unclassified" and s.semiotic_class is None and not exact:
            reading=initial_expansion(analysis.text,s,abbreviations)
            if reading:
                new_span=replace(s,semiotic_class="ABBREVIATION",status="classified",field="lexical_case")
                reason="initial_abbreviation_registry"
        elif (d.choice is None and d.reason=="unresolved_lexical_reading" and not d.evidence
              and s.semiotic_class in ("ABBREVIATION","SYMBOL")
              and not CONFLICT.search(left) and not CONFLICT.search(right)
              and all(a.span.semiotic_class==s.semiotic_class for a in exact)):
            options={}
            for a in exact:
                for i,c in enumerate(a.candidates):
                    options.setdefault(c.text,Choice(a.alternative_id,i))
            if 2<=len(options)<=min(4,max_candidates):
                if s.semiotic_class=="ABBREVIATION":
                    known={r["spoken"] for r in abbreviations.get(s.surface,[]) if r["mode"]=="EXPAND"}
                    if set(options)<=known:
                        try:
                            winners=[v for v in options if subject_agreement(analysis.text,s,v,bounded_parse)]
                        except (ValueError,RuntimeError):
                            winners=[]
                        if len(winners)==1:
                            reading,reason=winners[0],"lexical_subject_agreement"
                elif SYMBOL_MENTION.search(left):
                    # In an explicit mention context, use the registry's
                    # unique conventional name, not an arbitrary semantic
                    # expansion. This remains a provisional reading policy.
                    defaults={r["spoken"] for r in symbols.get(s.surface,[])
                              if r["mode"]=="READ_SYMBOL" and r["priority"]=="0"}
                    if len(defaults)==1 and defaults<=set(options):
                        reading,reason=next(iter(defaults)),"explicit_symbol_name"
                if reading:
                    choice=options[reading]
        elif d.choice is not None and s.semiotic_class=="ABBREVIATION":
            a=by_id[d.choice.alternative_id]
            raw=s.surface
            if (len(raw)==2 and raw.endswith(".") and raw[0] in alphabet
                    and not analysis.text[s.end:].strip() and not CONFLICT.search(left)
                    and (LETTER_LABEL.search(left) or (LETTER_VERB.search(left) and EXERCISE.search(left)))
                    and a.span.semiotic_class=="ABBREVIATION"
                    and a.candidates[d.choice.candidate_index].text==alphabet[raw[0]]):
                # The source dot becomes unclassified punctuation; preserve
                # the complete original spoken output, including that dot.
                reading,reason=alphabet[raw[0]],"terminal_letter_not_initial"
                new_span=replace(s,end=s.end-1,surface=raw[0],semiotic_class="LETTERS",
                                 status="classified",field="letter_mention",suffix="")
                tail=Decision(Span(s.end-1,s.end,".",None,"unclassified","name"),
                              "unclassified","sentence_punctuation")
        if not reason or not reading:
            result.append(d)
            continue
        if choice is None:
            if len({c.text for a in exact for c in a.candidates})>=max_candidates:
                result.append(d)
                continue
            alt=Alternative(next_id,replace(new_span,status="hypothesis"),None,
                            (Candidate(reading,0.0),),(),"lexical_context_realization",False)
            # Verify the letter refinement cannot alter spoken punctuation
            # or any other output, before publishing the refined decision.
            if tail is not None:
                probe=replace(analysis,alternatives=tuple(alternatives)+(alt,))
                old_choices=[x.choice for x in selection.decisions if x.choice is not None]
                old_choices=[Choice(next_id) if x==d.choice else x for x in old_choices]
                if reconstruct(probe,old_choices)!=selection.text:
                    result.append(d)
                    continue
            alternatives.append(alt)
            choice=Choice(next_id)
            next_id+=1
            generated=True
        result.append(replace(d,span=new_span,status="selected",choice=choice,reason=reason))
        if tail is not None:
            result.append(tail)
        trace.append({"start":new_span.start,"end":new_span.end,"surface":new_span.surface,
                      "class":new_span.semiotic_class,"reason":reason,"reading":reading,
                      "generated":generated,"alternative_id":choice.alternative_id,
                      "original_interval":[s.start,s.end],"previous_reason":d.reason})
    if not trace:
        return analysis,selection,()
    updated=replace(analysis,alternatives=tuple(alternatives))
    selected=replace(selection,decisions=tuple(result),
                     text=reconstruct(updated,[d.choice for d in result if d.choice is not None]))
    verify_protected_selection(updated,selected,protected)
    return updated,selected,tuple(trace)
