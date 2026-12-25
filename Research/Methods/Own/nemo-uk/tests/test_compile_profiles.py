"""Verify that the parallel compiler schedules each FAR key exactly once."""
import importlib.util
from pathlib import Path

def test_compilation_plan():
    path = Path(__file__).resolve().parents[1] / "scripts" / "compile_profiles.py"
    spec = importlib.util.spec_from_file_location("compile_profiles", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    assert module.plan(["strict", "expand", "simplify", "legacy", "strict"]) == [
        ("raw_classifier", "strict"), ("raw_classifier", "legacy"),
        ("candidate_verbalizer", "strict"), ("candidate_verbalizer", "expand"),
        ("candidate_verbalizer", "simplify"), ("candidate_verbalizer", "legacy")]
