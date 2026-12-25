"""LM-13/14 experimental UD adapters and feature prediction.

No gold labels, WFST dependencies or model downloads on import.
Exact source span alignment; unknown features remain None.
"""
from dataclasses import dataclass
import re


CASES = {"Nom":"nom","Gen":"gen","Dat":"dat","Acc":"acc","Ins":"ins","Loc":"loc"}
GENDERS = {"Masc":"m","Fem":"f","Neut":"n"}
ANIMACY = {"Anim":"animate","Inan":"inanimate"}
FEATURE_MAP = {"case":("Case",CASES), "gender":("Gender",GENDERS),
               "animacy":("Animacy",ANIMACY)}


@dataclass(frozen=True)
class UDToken:
    id: int
    text: str
    start: int
    end: int
    upos: str
    feats: dict
    head: int | None
    deprel: str
    lemma: str | None = None


def parse_feats(text):
    if not text or text == "_":
        return {}
    result = {}
    for item in text.split("|"):
        k, sep, v = item.partition("=")
        if not sep or not k or not v or k in result:
            raise ValueError("Invalid UD feature string")
        result[k] = v
    return result


def feature(token, key):
    ud, mapping = FEATURE_MAP[key]
    # Multiple-valued or unsupported UD values are not singleton evidence.
    return mapping.get(token.feats.get(ud))


MORPHOLOGY_STRATEGIES = ("direct", "dependency", "agreement")


def predict_features(text, start, end, tokens, *, strategy="dependency"):
    """Predict from source only. Dependency transfer is deliberately narrow.

    Numeral Case takes precedence; do not inherit noun Gen for nummod:gov.
    When no numeral Case exists, plain nummod permits noun agreement as
    a hypothesis, not a certainty. Gender/animacy from counted noun only
    through an explicit numeral dependency. Conflict -> unknown for that
    feature (except nummod:gov case, where disagreement is expected).
    """
    if strategy not in MORPHOLOGY_STRATEGIES:
        raise ValueError("Unknown strategy")
    if not 0 <= start < end <= len(text) or not re.fullmatch(r"[1-9][0-9]{0,11}",text[start:end]):
        raise ValueError("Expected exact bare positive CARDINAL span")
    values = {k:None for k in FEATURE_MAP}
    sources = {k:"unknown" for k in FEATURE_MAP}
    by_id = {t.id:t for t in tokens}
    if len(by_id)!=len(tokens):
        raise ValueError("Duplicate token IDs")
    matches = [t for t in tokens if t.start < end and start < t.end]
    if (len(matches)!=1 or matches[0].start!=start or matches[0].end!=end
            or matches[0].text!=text[start:end]):
        return {"features":values,"sources":sources,"status":"unaligned","target_id":None,"noun_id":None}
    target=matches[0]
    if target.upos!="NUM":
        return {"features":values,"sources":sources,"status":"not_num","target_id":target.id,"noun_id":None}
    # Explicit non-cardinal tags are outside this experiment.
    if target.feats.get("NumType") not in (None,"Card"):
        return {"features":values,"sources":sources,"status":"non_cardinal_tag","target_id":target.id,"noun_id":None}
    for k in values:
        values[k]=feature(target,k)
        if values[k] is not None:
            sources[k]="numeral"
    noun=None
    if strategy in ("dependency","agreement") and target.deprel in ("nummod","nummod:gov"):
        candidate=by_id.get(target.head)
        if candidate is not None and candidate.upos in ("NOUN","PROPN"):
            noun=candidate
            for k in values:
                if k=="case" and target.deprel!="nummod":
                    continue
                other=feature(noun,k)
                if other is None:
                    continue
                if values[k] is None:
                    values[k]=other
                    sources[k]="counted_noun"
                elif values[k]!=other:
                    values[k]=None
                    sources[k]="conflict"
    # Experimental agreement policy: a surface-inflected adjacent common
    # noun supplies evidence unavailable in the written numeral. Never
    # transfer governed Gen as numeral case. Keep the original dependency
    # policy unchanged for baseline comparisons.
    agreement=None
    if strategy=="agreement" and noun is not None:
        agreement={"relation":target.deprel,"numeral_features":dict(target.feats),
                   "noun_features":dict(noun.feats),"noun":noun.text,"overrides":{}}
        if (noun.upos=="NOUN" and end<noun.start<noun.end<=len(text)
                and text[noun.start:noun.end]==noun.text
                and text[end:noun.start].isspace()):
            noun_case=feature(noun,"case")
            # Only unambiguous oblique agreement, not governed Gen.
            if target.deprel=="nummod" and noun_case in ("dat","ins","loc"):
                if values["case"]!=noun_case:
                    agreement["overrides"]["case"]={"from":values["case"],"to":noun_case}
                values["case"]=noun_case
                sources["case"]="adjacent_noun_oblique"
            # Gender matters for final one/two, except eleven/twelve.
            value=int(text[start:end])
            noun_gender=feature(noun,"gender")
            if value%10 in (1,2) and value%100 not in (11,12) and noun_gender:
                if values["gender"]!=noun_gender:
                    agreement["overrides"]["gender"]={"from":values["gender"],"to":noun_gender}
                values["gender"]=noun_gender
                sources["gender"]="adjacent_noun_gender"
    # Accusative is the only animacy-dependent cardinal branch. Keep raw
    # animacy prediction for audit, but constrain only accusative bundles.
    return {"features":values,"sources":sources,"status":"predicted" if any(v is not None for v in values.values()) else "no_features",
            "target_id":target.id,"noun_id":noun.id if noun else None,
            **({"agreement":agreement} if strategy=="agreement" else {})}


class SpacyAdapter:
    def __init__(self, model="uk_core_news_sm"):
        import spacy
        self.nlp=spacy.load(model,disable=["ner"])
        if not {"morphologizer","parser"} <= set(self.nlp.pipe_names):
            raise ValueError("spaCy model must provide morphology and dependencies")
        self.metadata={"backend":"spacy","library_version":spacy.__version__,
                       "model":model,"model_version":self.nlp.meta.get("version"),
                       "pipeline":self.nlp.pipe_names,"device":"cpu"}
    def parse(self,text):
        doc=self.nlp(text)
        return [UDToken(t.i+1,t.text,t.idx,t.idx+len(t.text),t.pos_,
                        t.morph.to_dict(),None if t.head.i==t.i else t.head.i+1,
                        t.dep_,t.lemma_) for t in doc]


class StanzaAdapter:
    def __init__(self, model_dir=None):
        import stanza
        kwargs={"lang":"uk","processors":"tokenize,pos,lemma,depparse",
                "use_gpu":False,"download_method":None}
        if model_dir is not None:
            kwargs["dir"]=model_dir
        self.nlp=stanza.Pipeline(**kwargs)
        # Record actual paths and file hashes; no assumption about the
        # package selected by the installed Stanza resource version.
        from pathlib import Path
        import hashlib
        artifacts={}
        for name, processor in self.nlp.processors.items():
            files={}
            for key,value in processor.config.items():
                if key.endswith("_path") and isinstance(value,str) and Path(value).is_file():
                    h=hashlib.sha256()
                    with open(value,"rb") as f:
                        for block in iter(lambda:f.read(1024*1024),b""):
                            h.update(block)
                    files[key]={"name":Path(value).name,"sha256":h.hexdigest()}
            artifacts[name]=files
        self.metadata={"backend":"stanza","library_version":stanza.__version__,
                       "model":"uk/default","processors":artifacts,"device":"cpu"}
    def parse(self,text):
        doc=self.nlp(text)
        result=[]
        base=0
        for sentence in doc.sentences:
            # Token offsets are reliable for singleton words. A multiword
            # token cannot authorize exact alignment of its component words.
            for token in sentence.tokens:
                if len(token.words)!=1:
                    continue
                w=token.words[0]
                if token.start_char is None or token.end_char is None:
                    continue
                result.append(UDToken(base+w.id,w.text,token.start_char,token.end_char,
                                      w.upos,parse_feats(w.feats),base+w.head if w.head else None,
                                      w.deprel,w.lemma))
            base+=len(sentence.words)
        return result

POLICIES=("unfiltered","predicted_case","predicted_features")

def permits(bundle, predicted, policy):
    if policy not in POLICIES:
        raise ValueError("Unknown filter policy")
    if policy=="unfiltered":
        return True
    if predicted["case"] is not None and bundle["case"]!=predicted["case"]:
        return False
    if policy=="predicted_case":
        return True
    if predicted["gender"] is not None and bundle["gender"]!=predicted["gender"]:
        return False
    # Apply animacy only on accusative branches, even if case unknown.
    if bundle["case"]=="acc" and predicted["animacy"] is not None:
        return bundle["animacy"]==predicted["animacy"]
    return True
