"""Runtime-only semantic input and constrained decision helpers."""

LABELS = ("CARDINAL", "DIGIT", "TIME", "DURATION/HM", "DURATION/MS", "DATE", "FRACTION", "KEEP")
SHAPE_LABELS = {
    "integer": ("CARDINAL", "DIGIT", "KEEP"),
    "colon": ("TIME", "DURATION/HM", "DURATION/MS", "KEEP"),
    "slash": ("DATE", "FRACTION", "KEEP"),
}


def features(record, mode):
    if mode == "shape":
        return record["shape"]
    a, b = record["start"], record["end"]
    surface = record["surface"] if mode == "original" else record["shape"]
    return record["text"][:a] + " [SPAN] " + surface + " [/SPAN] " + record["text"][b:]


def choose(scores, permitted, margin=0):
    """Restrict scores to supported decisions, KEEP always allowed."""
    ranked = sorted(((score, label) for label, score in scores.items()
                     if label in permitted), key=lambda x: (-x[0], x[1]))
    if not ranked or "KEEP" not in permitted:
        raise ValueError("KEEP must be available")
    if len(ranked) == 1:
        return ranked[0][1], None
    gap = ranked[0][0] - ranked[1][0]
    return (ranked[0][1] if gap > max(margin, 1e-9) else "KEEP"), gap
