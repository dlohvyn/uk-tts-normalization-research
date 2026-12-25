"""Conservative cache dependency policy: runtime-only changes do not rebuild."""
from nemo_text_processing.text_normalization.uk.graph_utils import fingerprint, RUNTIME_ONLY


def test_runtime_only_fingerprint(tmp_path):
    (tmp_path / "taggers").mkdir()
    grammar = tmp_path / "taggers" / "cardinal.py"
    grammar.write_text("original")
    original = fingerprint(tmp_path)
    for name in RUNTIME_ONLY:
        p = tmp_path / name
        p.write_text("runtime code")
        assert fingerprint(tmp_path) == original
        p.write_text("changed runtime code")
        assert fingerprint(tmp_path) == original
    grammar.write_text("changed grammar")
    assert fingerprint(tmp_path) != original


def test_new_dependencies_invalidate(tmp_path):
    original = fingerprint(tmp_path)
    (tmp_path / "unknown.py").write_text("new dependency")
    changed = fingerprint(tmp_path)
    assert changed != original
    (tmp_path / "lexicon.tsv").write_text("1\tone")
    assert fingerprint(tmp_path) != changed
