"""Link the Ukrainian source into a local NeMo source checkout; no network access."""
import argparse
import ast
from pathlib import Path
import os
import shutil
import tempfile
import subprocess

ROOT = Path(__file__).resolve().parent
BRANCH = """        elif lang == 'uk':
            from nemo_text_processing.text_normalization.uk.taggers.tokenize_and_classify import ClassifyFst
            from nemo_text_processing.text_normalization.uk.verbalizers.verbalize_final import VerbalizeFinalFst
"""

def patched_source(source):
    tree = ast.parse(source)
    if 'from nemo_text_processing.text_normalization.uk.taggers.tokenize_and_classify import ClassifyFst' not in source:
        lines = source.splitlines(keepends=True)
        matches = [n for n in ast.walk(tree) if isinstance(n, ast.Raise)
                   and 'has not been supported yet' in ast.get_source_segment(source, n)]
        if len(matches) != 1:
            raise ValueError('Unsupported upstream language dispatch; review manually')
        index = matches[0].lineno - 2
        if lines[index].strip() != 'else:' or not lines[index].startswith('        else:'):
            raise ValueError('Unexpected language dispatch indentation')
        lines.insert(index, BRANCH)
        source = ''.join(lines)
    tree = ast.parse(source)
    calls = [n for n in ast.walk(tree) if isinstance(n, ast.Call)
             and any(isinstance(a, ast.Constant) and a.value == '--language' for a in n.args)]
    if len(calls) != 1:
        raise ValueError('Unsupported upstream CLI language registration')
    choices = next((k.value for k in calls[0].keywords if k.arg == 'choices'), None)
    if not isinstance(choices, ast.List):
        raise ValueError('Expected a literal language choices list')
    if 'uk' not in ast.literal_eval(choices):
        lines = source.splitlines(keepends=True)
        index = choices.end_lineno - 1
        # Current upstream uses an ASCII literal list; fail safely otherwise.
        before, rest = lines[index][:choices.end_col_offset-1], lines[index][choices.end_col_offset-1:]
        if not rest.startswith(']'):
            raise ValueError('Unexpected CLI list format')
        lines[index] = before + (" 'uk'" if before.rstrip().endswith(',') else ", 'uk'") + rest
        source = ''.join(lines)
    ast.parse(source)
    return source

def inventory(root):
    """Verify every path and byte before retiring a legacy copy."""
    entries = {}
    for path in root.rglob("*"):
        rel = path.relative_to(root)
        if path.is_symlink():
            raise FileExistsError(f"Unexpected link in {root}: {rel}")
        if "__pycache__" in rel.parts and (path.is_dir() or path.suffix == ".pyc"):
            continue
        if path.is_dir():
            entries[rel] = None
        elif path.is_file():
            entries[rel] = path.read_bytes()
        else:
            raise FileExistsError(f"Unexpected file type: {path}")
    return entries


def install(checkout, *, migrate_copy=False):
    checkout = Path(checkout).resolve()
    source = ROOT / "uk"
    target = checkout / "nemo_text_processing" / "text_normalization"
    normalize = target / "normalize.py"
    dest = target / "uk"
    if not normalize.is_file() or not (source / "__init__.py").is_file():
        raise FileNotFoundError("Expected a NeMo checkout and the repository uk/ package")
    commit = subprocess.check_output(
        ["git", "-C", str(checkout), "rev-parse", "HEAD"], text=True
    ).strip()
    pinned = (ROOT / ".research-env/upstream-sha.txt").read_text().strip()
    if commit != pinned:
        raise ValueError(f"Expected NeMo revision {pinned}, found {commit}")
    current = normalize.read_text(encoding="utf-8")
    updated = patched_source(current)
    linked = dest.is_symlink()
    if linked:
        if dest.resolve() != source.resolve():
            raise FileExistsError(f"Refusing to replace unrelated or broken link: {dest}")
    elif dest.exists():
        if not migrate_copy or not dest.is_dir():
            raise FileExistsError(f"{dest} exists. Use --migrate-copy for an identical copy")
        if inventory(dest) != inventory(source):
            raise FileExistsError(f"{dest} differs from {source}. Preserve and reconcile edits first")
    if not linked or current != updated:
        # Stage on the same filesystem. Restore the old directory if registration fails.
        with tempfile.TemporaryDirectory(dir=target) as tmp:
            backup = Path(tmp) / "previous"
            if current != updated:
                patch = Path(tmp) / "normalize.py"
                patch.write_text(updated, encoding="utf-8")
                shutil.copymode(normalize, patch)
            if not linked and dest.exists():
                dest.rename(backup)
            created = False
            try:
                if not linked:
                    dest.symlink_to(os.path.relpath(source, target), target_is_directory=True)
                    created = True
                if current != updated:
                    patch.replace(normalize)
            except BaseException:
                if created:
                    dest.unlink()
                if backup.exists():
                    backup.rename(dest)
                raise
    print(f"NeMo {commit}: {dest} -> {source}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("checkout", type=Path, nargs="?", default=ROOT / "NeMo-text-processing")
    parser.add_argument("--migrate-copy", action="store_true",
                        help="Replace a byte-identical legacy directory with a relative symlink")
    args = parser.parse_args()
    install(args.checkout, migrate_copy=args.migrate_copy)
