"""M06B-02: run the pinned independent B1 package on common DEV inputs."""
import argparse
import hashlib
import importlib
import io
import json
from pathlib import Path, PurePosixPath
import platform
import subprocess
import sys
import tarfile
import tempfile

from compare_core_dev import ROOT, SCOPE, checked_inputs, sha, write, write_rows

REV = "5c440b896050c1d8c5ff24cdd0d162d2636644dd"
PREFIX = "code/rule_based_tn/rule_based"


def extract_package(raw, dest):
    """Only the pinned regular package files; no checkout mutation."""
    hashes = {}
    with tarfile.open(fileobj=io.BytesIO(raw), mode="r:") as archive:
        for member in archive:
            path = PurePosixPath(member.name)
            if path.is_absolute() or ".." in path.parts:
                raise ValueError("Invalid archive path")
            if member.isdir():
                continue
            if not member.isfile() or not path.is_relative_to(PurePosixPath(PREFIX)):
                raise ValueError("Unexpected archive member")
            relative = path.relative_to(PurePosixPath(PREFIX).parent)
            target = dest.joinpath(*relative.parts)
            if target.suffix not in (".py", ".json") or relative.as_posix() in hashes:
                raise ValueError("Unexpected or duplicate package file")
            with archive.extractfile(member) as stream:
                content = stream.read()
            target.parent.mkdir(parents=True, exist_ok=True)
            with target.open("xb") as stream:
                stream.write(content)
            hashes[relative.as_posix()] = hashlib.sha256(content).hexdigest()
    if "rule_based/__init__.py" not in hashes or "rule_based/core.py" not in hashes:
        raise ValueError("Incomplete pinned package")
    return hashes


def verify_package_origin(package, root):
    """Compare canonical paths; macOS temporary dirs may use /var aliases."""
    expected = (root.resolve() / "rule_based" / "__init__.py").resolve()
    origin = getattr(package, "__file__", None)
    if origin is None or Path(origin).resolve() != expected:
        raise ValueError("Unexpected rule package origin")


def predict_rows(inputs, factory):
    engines = {}
    predictions = []
    for row in inputs:
        locale = row["format_locale"] or "uk-UA"
        if locale not in ("uk-UA", "en-GB", "en-US"):
            raise ValueError("Unsupported declared locale")
        if locale not in engines:
            engines[locale] = factory(locale=locale, punctuation_policy="preserve_terminal")
        result = engines[locale].normalize(row["text"])
        if not isinstance(result.text, str):
            raise ValueError("Invalid B1 output")
        predictions.append({"id": row["id"], "output": result.text})
    return predictions


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dissertation-root", type=Path, required=True)
    parser.add_argument("--directory", type=Path, default=ROOT / "outputs/m06b-dev-calibration-v1")
    args = parser.parse_args()
    directory = args.directory.resolve()
    if not directory.is_relative_to((ROOT / "outputs").resolve()):
        parser.error("DEV output directory must be under repository outputs/")
    manifest, inputs = checked_inputs(directory)
    pred = directory / "B1.predictions.jsonl"
    meta = directory / "B1.run.json"
    if pred.exists() or meta.exists():
        raise ValueError("B1 prediction output already exists")
    # Extract exactly the reviewed commit's package, not an arbitrary worktree.
    raw = subprocess.run(["git", "-C", str(args.dissertation_root.resolve()),
                          "archive", "--format=tar", REV, PREFIX],
                         check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE).stdout
    with tempfile.TemporaryDirectory(prefix="m06b-b1-") as tmp:
        root = Path(tmp).resolve()
        hashes = extract_package(raw, root)
        if any(name == "rule_based" or name.startswith("rule_based.") for name in sys.modules):
            raise ValueError("Rule package already imported")
        sys.path.insert(0, str(root))
        try:
            package = importlib.import_module("rule_based")
            verify_package_origin(package, root)
            predictions = predict_rows(inputs, package.core_normalizer)
        finally:
            sys.path.pop(0)
    write_rows(pred, predictions)
    write(meta, {"schema": "tn-dev-method-run-1", "scope": SCOPE, "method": "B1",
                 "inputs_sha256": manifest["inputs_sha256"], "predictions_sha256": sha(pred),
                 "records": len(predictions),
                 "identity": {"repository": "nlp-research2/dissertation-research",
                              "revision": REV, "package_files_sha256": hashes,
                              "version": "0.6.0", "python": platform.python_version(),
                              "platform": platform.platform()},
                 "config": {"factory": "core_normalizer", "punctuation_policy": "preserve_terminal",
                            "locale": "record format_locale or uk-UA",
                            "latin_names": "en-GB", "symbol_mode": "READ_SYMBOL",
                            "external_morphology": False, "caller_locks": False}})
    print(json.dumps({"status": "DEV_PREDICTIONS_WRITTEN", "method": "B1",
                      "records": len(predictions), "revision": REV}, sort_keys=True))


if __name__ == "__main__":
    main()
