"""Experimental, source-only integer semantic evidence.

Use complete span, local code labels and exact UD numeral dependencies.
No value-specific rules, gold metadata, grammar additions or model training.
"""
import re

# A small lexical inventory of identifier *labels*, not identifier values.
# Restrict to an adjacent label phrase; do not infer from document topic.
_LABEL=re.compile(r"(?<![\w-])(?:код|номер|пароль|(?:pin|пін)[- ]?код|ідентифікатор|ключ)"
                  r"(?:\s+(?:підтвердження|доступу|відстеження|замовлення|бронювання|"
                  r"заявки|запису|партії|квитка))?\s*(?:[:=—–]\s*)?[«“\"]?\s*$",re.I)
_COPY=re.compile(r"^\s*[»”\"]?\s*(?:треба\s+|потрібно\s+)?"
                 r"(?:зберегти|залишити|залиште|скопіюйте)\s+"
                 r"(?:дослівно|без\s+змін|у\s+первісному\s+записі)(?!\w)",re.I)
_UNCERTAIN=re.compile(r"(?<!\w)(?:не|або|чи)\s*$",re.I)
_REFERENCE_NOUNS={"код","номер","пароль","ідентифікатор","ключ","артикул",
                  "версія","позначення","запис","значення","число"}


def lexical_integer_evidence(text,start,end):
    surface=text[start:end]
    if not re.fullmatch(r"[0-9]{1,12}",surface):
        return None,"out_of_scope"
    left=re.split(r"[.!?;\n]",text[max(0,start-128):start])[-1]
    right=re.split(r"[.!?;\n]",text[end:end+128])[0]
    label=_LABEL.search(left)
    if label and not _UNCERTAIN.search(left[:label.start()]):
        if _COPY.search(right):
            return "KEEP","explicit_identifier_copy"
        return "DIGIT","adjacent_identifier_label"
    return None,"no_adjacent_label"


def syntactic_integer_evidence(text,start,end,tokens):
    """Adjacent counted noun with exact alignment and explicit UD relation.

    Parser output is fallible evidence. Require a forward adjacent NOUN,
    not PROPN or reference noun; never transfer from another clause.
    """
    if not re.fullmatch(r"[1-9][0-9]{0,11}",text[start:end]):
        return None,"unsupported_integer_shape"
    matches=[t for t in tokens if t.start<end and start<t.end]
    if len(matches)!=1:
        return None,"unaligned_numeral"
    target=matches[0]
    if (target.start,target.end,target.text)!=(start,end,text[start:end]) or target.upos!="NUM":
        return None,"unaligned_numeral"
    if target.feats.get("NumType") not in (None,"Card") or target.deprel not in ("nummod","nummod:gov"):
        return None,"no_cardinal_dependency"
    heads=[t for t in tokens if t.id==target.head]
    if len(heads)!=1:
        return None,"unknown_counted_noun"
    noun=heads[0]
    if (noun.upos!="NOUN" or not noun.lemma or noun.lemma.casefold() in _REFERENCE_NOUNS
            or not end<noun.start<noun.end<=len(text) or text[noun.start:noun.end]!=noun.text
            or not text[end:noun.start].isspace()):
        return None,"no_adjacent_counted_noun"
    return "CARDINAL","adjacent_counted_noun_dependency"
