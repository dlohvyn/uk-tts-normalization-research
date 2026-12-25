"""DEV scoring uses the first reference for edit rates and all targets for acceptance."""
from collections import Counter, defaultdict

SPLITS = {
    "core_dev": "standard-core/dev.jsonl",
    "core_dev_synthetic": "standard-core/dev-synthetic.jsonl",
    "extension_dev": "standard-extension/dev.jsonl",
}


def distance(source, target):
    """Unit-cost Levenshtein distance for strings or word sequences."""
    if source == target:
        return 0
    if len(source) > len(target):
        source, target = target, source
    if not source:
        return len(target)
    masks = defaultdict(int)
    for i, item in enumerate(source):
        masks[item] |= 1 << i
    positive, negative = -1, 0
    top = 1 << (len(source) - 1)
    score = len(source)
    for item in target:
        equal = masks[item]
        xv = equal | negative
        xh = (((equal & positive) + positive) ^ positive) | equal
        ph = negative | ~(xh | positive)
        mh = positive & xh
        score += bool(ph & top) - bool(mh & top)
        ph = (ph << 1) | 1
        mh <<= 1
        positive = mh | ~(xv | ph)
        negative = ph & xv
    return score


def reference(text, spans):
    pieces = []
    end = len(text)
    for span in sorted(spans, key=lambda s: s["start"], reverse=True):
        start, stop = span["start"], span["end"]
        if not 0 <= start < stop <= end or not span["targets"]:
            raise ValueError("Invalid reference span")
        pieces.extend((text[stop:end], span["targets"][0]["text"]))
        end = start
    return text[:end] + "".join(reversed(pieces))


def accepted(text, spans, output):
    starts, prior = {0}, 0
    for span in sorted(spans, key=lambda s: s["start"]):
        literal = text[prior:span["start"]]
        starts = {at + len(literal) + len(t["text"]) for at in starts
                  for t in span["targets"] if output.startswith(literal + t["text"], at)}
        if not starts:
            return False
        prior = span["end"]
    return any(output[at:] == text[prior:] for at in starts)


def score(text, spans, gold, output):
    words, gold_words = output.split(), gold.split()
    keep = bool(spans) and all(s["targets"][0].get("reading_mode") == "KEEP" for s in spans)
    return Counter(n=1, exact=int(output == gold), accepted=int(accepted(text, spans, output)),
                   word_edits=distance(words, gold_words), word_ref=len(gold_words),
                   char_edits=distance(output, gold), char_ref=len(gold),
                   negative=int(not spans), negative_preserved=int(not spans and output == text),
                   keep=int(keep), keep_preserved=int(keep and output == text))


def metrics(counts):
    return dict(counts, EM=100 * counts["exact"] / counts["n"] if counts["n"] else 0,
                WER=100 * counts["word_edits"] / counts["word_ref"] if counts["word_ref"] else 0,
                CER=100 * counts["char_edits"] / counts["char_ref"] if counts["char_ref"] else 0)
