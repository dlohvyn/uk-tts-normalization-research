"""Synthetic B1 adapter tests, no external package execution."""
import io
from pathlib import Path
import sys
import tarfile
import tempfile
from types import SimpleNamespace
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from compare_rule_based_dev import extract_package, predict_rows, verify_package_origin, PREFIX


def archive(files):
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:") as tar:
        for name, content in files.items():
            info = tarfile.TarInfo(name)
            info.size = len(content)
            tar.addfile(info, io.BytesIO(content))
    return buf.getvalue()


class AdapterTests(unittest.TestCase):
    def test_extract(self):
        raw = archive({PREFIX+"/__init__.py":b"# init", PREFIX+"/core.py":b"# core",
                       PREFIX+"/resources/x.json":b"{}"})
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            hashes = extract_package(raw, root)
            self.assertEqual(len(hashes), 3)
            self.assertEqual((root/"rule_based/core.py").read_bytes(), b"# core")

    def test_path_guard(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(ValueError):
                extract_package(archive({"../x.py":b"x"}), Path(tmp))

    def test_incomplete(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(ValueError):
                extract_package(archive({PREFIX+"/core.py":b"x"}), Path(tmp))

    def test_input_only_and_locale(self):
        calls = []
        def factory(**kwargs):
            calls.append(kwargs)
            return SimpleNamespace(normalize=lambda text: SimpleNamespace(text=text+"!"))
        rows = [{"id":str(i),"text":"x","format_locale":loc}
                for i,loc in enumerate(("uk-UA","en-US","uk-UA"))]
        self.assertEqual(predict_rows(rows,factory), [{"id":str(i),"output":"x!"} for i in range(3)])
        self.assertEqual([x["locale"] for x in calls], ["uk-UA","en-US"])

    def test_origin_accepts_symlink_alias(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp).resolve()
            actual = base / "actual"
            package = actual / "rule_based" / "__init__.py"
            package.parent.mkdir(parents=True)
            package.touch()
            alias = base / "alias"
            alias.symlink_to(actual, target_is_directory=True)
            verify_package_origin(SimpleNamespace(__file__=str(package)), alias)

    def test_origin_rejects_other_package(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            with self.assertRaises(ValueError):
                verify_package_origin(SimpleNamespace(__file__=str(root/"other"/"__init__.py")), root)
            with self.assertRaises(ValueError):
                verify_package_origin(SimpleNamespace(__file__=None), root)

    def test_unsupported_locale(self):
        with self.assertRaises(ValueError):
            predict_rows([{"id":"a","text":"x","format_locale":"fr-FR"}],None)

if __name__ == "__main__":
    unittest.main()
