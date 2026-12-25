import sys
from pathlib import Path
import ast
import shutil
import pytest
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import install_extension as installer
from install_extension import patched_source

SOURCE = 'class Normalizer:\n    def __init__(self, lang):\n        if lang == "en":\n            pass\n        else:\n            raise NotImplementedError(f"Language {lang} has not been supported yet.")\n\ndef parse_args():\n    parser.add_argument("--language", choices=["en", "de"])\n'

def test_registration():
    result = patched_source(SOURCE)
    ast.parse(result)
    assert "elif lang == 'uk':" in result
    assert "'uk'" in result
    assert any(isinstance(n, ast.List) and ast.literal_eval(n) == ["en", "de", "uk"] for n in ast.walk(ast.parse(result)))
    assert patched_source(result) == result

def test_unknown_source_rejected():
    with pytest.raises(ValueError):
        patched_source('pass')


@pytest.fixture
def checkout(tmp_path, monkeypatch):
    root = tmp_path / "project"
    (root / "uk").mkdir(parents=True)
    (root / "uk/__init__.py").write_text("# source")
    (root / ".research-env").mkdir()
    (root / ".research-env/upstream-sha.txt").write_text("pinned")
    monkeypatch.setattr(installer, "ROOT", root)
    monkeypatch.setattr(installer.subprocess, "check_output", lambda *a, **kw: "pinned")
    checkout = root / "NeMo-text-processing"
    target = checkout / "nemo_text_processing/text_normalization"
    target.mkdir(parents=True)
    (target / "normalize.py").write_text(SOURCE)
    return checkout, target / "uk", root / "uk"


def test_live_link_and_repeat(checkout):
    repo, dest, source = checkout
    installer.install(repo)
    assert dest.is_symlink() and dest.samefile(source)
    assert not dest.readlink().is_absolute()
    (source / "new.py").write_text("value = 42")
    assert (dest / "new.py").read_text() == "value = 42"
    normalize = dest.with_name("normalize.py")
    before = normalize.stat().st_mtime_ns, dest.lstat().st_ino
    installer.install(repo)
    assert before == (normalize.stat().st_mtime_ns, dest.lstat().st_ino)
    assert normalize.read_text() == patched_source(SOURCE)


def test_explicit_copy_migration(checkout):
    repo, dest, source = checkout
    shutil.copytree(source, dest)
    (dest / "__pycache__").mkdir()
    (dest / "__pycache__/module.pyc").write_bytes(b"cache")
    with pytest.raises(FileExistsError):
        installer.install(repo)
    installer.install(repo, migrate_copy=True)
    assert dest.is_symlink() and dest.samefile(source)


@pytest.mark.parametrize("case", ["different", "extra", "broken", "other"])
def test_preserve_local_work(checkout, case):
    repo, dest, source = checkout
    if case in ("broken", "other"):
        dest.symlink_to(repo / "missing" if case == "broken" else source.parent)
    else:
        shutil.copytree(source, dest)
        local = dest / ("extra.tsv" if case == "extra" else "__init__.py")
        local.write_text("# edited")
    with pytest.raises(FileExistsError):
        installer.install(repo, migrate_copy=True)
    assert dest.with_name("normalize.py").read_text() == SOURCE
    if case in ("broken", "other"):
        assert dest.is_symlink()
    else:
        assert local.read_text() == "# edited"


def test_wrong_revision(checkout):
    repo, dest, source = checkout
    (source.parent / ".research-env/upstream-sha.txt").write_text("other")
    with pytest.raises(ValueError, match="revision"):
        installer.install(repo)
    assert not dest.exists()


def test_failed_link_restores_copy(checkout, monkeypatch):
    repo, dest, source = checkout
    shutil.copytree(source, dest)

    def denied(*args, **kwargs):
        raise PermissionError("no symlinks")

    monkeypatch.setattr(Path, "symlink_to", denied)
    with pytest.raises(PermissionError):
        installer.install(repo, migrate_copy=True)
    assert not dest.is_symlink()
    assert (dest / "__init__.py").read_text() == "# source"
    assert dest.with_name("normalize.py").read_text() == SOURCE


def test_installed_grammar_uses_repository_source():
    from nemo_text_processing.text_normalization.uk import graph_utils

    assert graph_utils.ROOT.samefile(installer.ROOT / "uk")
