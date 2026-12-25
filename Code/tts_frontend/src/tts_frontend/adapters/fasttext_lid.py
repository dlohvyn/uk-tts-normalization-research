"""Language rankings from a local fastText language identification model."""

from hashlib import file_digest
from pathlib import Path
from threading import Lock

from ..core.languages import language_tag

LID176_FTZ_SHA256 = "8f3472cfe8738a7b6099e8e999c3cbfae0dcd15696aac7d7738a8039db603e83"


class FastTextLanguageDetector:
    """Rank languages using a caller-supplied fastText model with ISO language labels."""

    method = "fasttext"

    def __init__(self, model_path: str | Path, *, top_k: int = 3, sha256: str | None = None):
        if type(top_k) is not int or top_k < 2:
            raise ValueError("top_k must be at least two for the language margin.")
        self.model_path = Path(model_path).expanduser().resolve()
        self.top_k = top_k
        self.sha256 = sha256
        self._model = None
        self._lock = Lock()

    def _load(self):
        with self._lock:
            if self._model is None:
                if not self.model_path.is_file():
                    raise FileNotFoundError(f"fastText model not found: {self.model_path}")
                if self.sha256 is not None:
                    with self.model_path.open("rb") as stream:
                        actual = file_digest(stream, "sha256").hexdigest()
                    if actual != self.sha256:
                        raise ValueError("fastText model checksum does not match.")
                import fasttext

                self._model = fasttext.load_model(str(self.model_path))
            return self._model

    def rank(self, texts: list[str]) -> list[list[tuple[str, float]]]:
        if not isinstance(texts, list) or any(not isinstance(text, str) for text in texts):
            raise TypeError("rank expects a list of strings.")
        results: list[list[tuple[str, float]]] = [[] for _ in texts]
        indices = [index for index, text in enumerate(texts) if any(c.isalpha() for c in text)]
        if not indices:
            return results
        model = self._load()
        # The batch API accepts NumPy 2 and fastText requires one line per input.
        lines = [" ".join(texts[index].split()) for index in indices]
        labels, scores = model.predict(lines, k=self.top_k)
        for index, row_labels, row_scores in zip(indices, labels, scores, strict=True):
            ranked = []
            for label, score in zip(row_labels, row_scores, strict=True):
                if not label.startswith("__label__"):
                    raise ValueError(f"Unexpected fastText label {label!r}.")
                code = language_tag(label.removeprefix("__label__").replace("_", "-"))
                ranked.append((code, min(1.0, max(0.0, float(score)))))
            results[index] = ranked
        return results
