"""Run the regression suite and generate minimal Markdown and JUnit reports."""
from datetime import datetime, timezone
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path
import platform
import argparse
import json
import os
import subprocess
import sys
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "outputs"
XML = OUTPUT / "test-report.xml"
MD = OUTPUT / "test-report.md"
PREPARATION = OUTPUT / "grammar-preparation.jsonl"


def revision(directory):
    try:
        return subprocess.check_output(
            ["git", "-C", str(directory), "rev-parse", "--short", "HEAD"],
            text=True, stderr=subprocess.DEVNULL,
        ).strip()
    except (OSError, subprocess.CalledProcessError):
        return "unknown"


def package_version(name):
    try:
        return version(name)
    except PackageNotFoundError:
        return "not installed"


def render_report(xml, exit_code, cache_dir=None, *, preparation=None, targets=None):
    lines = [
        "# Ukrainian NeMo — regression test report", "",
        f"- UTC: {datetime.now(timezone.utc).isoformat(timespec='seconds')}",
        f"- Extension revision: {revision(ROOT)}",
        f"- Platform: {platform.system()} {platform.machine()}",
        f"- Python: {platform.python_version()}",
        f"- Pynini: {package_version('pynini')}",
        f"- NeMo: {package_version('nemo-text-processing')}",
        f"- Status: {'PASS' if exit_code == 0 else 'FAIL / INCOMPLETE'}",
        f"- pytest exit code: {exit_code}",
        f"- Sentence graph cache: {cache_dir or 'memory-only'}",
        f"- Scope: {'FULL' if not targets else 'TARGETED: ' + ', '.join(targets)}", "",
    ]
    try:
        root = ET.parse(xml).getroot()
    except (OSError, ET.ParseError) as exc:
        return "\n".join(lines + [f"JUnit results unavailable: {exc}", ""])

    suites = [root] if root.tag == "testsuite" else root.findall("testsuite")
    totals = {key: sum(int(s.get(key, "0")) for s in suites)
              for key in ("tests", "failures", "errors", "skipped")}
    duration = sum(float(s.get("time", "0")) for s in suites)
    passed = totals["tests"] - totals["failures"] - totals["errors"] - totals["skipped"]
    lines.extend([
        "| Metric | Result |", "|---|---:|",
        f"| Total reported | {totals['tests']} |",
        f"| Passed | {passed} |",
        f"| Failed | {totals['failures']} |",
        f"| Errors | {totals['errors']} |",
        f"| Skipped | {totals['skipped']} |",
        f"| Suite duration (s) | {duration:.3f} |", "",
        "## Non-passing cases", "",
    ])
    found = False
    for case in root.iter("testcase"):
        for status in ("failure", "error", "skipped"):
            for detail in case.findall(status):
                found = True
                name = case.get("name", "unknown")
                module = case.get("classname", "")
                lines.extend([f"- {status.upper()}: {module}::{name}", ""])
                message = detail.text or detail.get("message", "")
                lines.extend("    " + line for line in message.splitlines())
                lines.append("")
    if not found:
        lines.extend(["None.", ""])
    lines.extend([
        "Regression tests only. Pass counts are not corpus normalization accuracy.",
        "Suite duration includes setup and compilation; it is not inference latency.",
        "", "## Slowest regression cases (setup + call + teardown)", "",
        "| Test | Seconds |", "|---|---:|",
        *[f"| {case.get('classname', '')}::{case.get('name', '').replace(chr(124), chr(92)+chr(124))} | {float(case.get('time', '0')):.3f} |"
          for case in sorted(root.iter("testcase"), key=lambda c: float(c.get("time", "0")), reverse=True)[:10]],
        "",
    ])
    preparation = preparation or PREPARATION
    if preparation.exists():
        events = [json.loads(line) for line in preparation.read_text(encoding="utf-8").splitlines()]
        lines.extend(["## Graph preparation events", "", "| Graph | Source | Seconds | States |", "|---|---|---:|---:|"])
        lines.extend(f"| {e['key']} | {e['source']} | {e['seconds']:.3f} | {e['states']} |" for e in events)
        lines.extend(["", "Preparation includes shared primitive compilation and optional FAR I/O.", ""])
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cache-dir", type=Path, help="Reuse fingerprinted sentence FAR graphs across runs")
    parser.add_argument("--target", action="append", help="Relative pytest target under tests/; repeatable")
    parser.add_argument("--output-dir", type=Path, default=OUTPUT)
    parser.add_argument("--compile-jobs", type=int, help="Precompile all six profile graphs, then test")
    args = parser.parse_args()
    cache_dir = str(args.cache_dir.expanduser().resolve()) if args.cache_dir else None
    if args.compile_jobs is not None and (args.compile_jobs < 1 or not cache_dir):
        parser.error("--compile-jobs requires positive jobs and --cache-dir")
    targets = args.target or ["tests"]
    for target in targets:
        if not (ROOT / target.split("::", 1)[0]).resolve().is_relative_to(ROOT / "tests"):
            parser.error("Targets must be under tests/")
    output = args.output_dir.expanduser().resolve()
    if args.target and output == OUTPUT:
        parser.error("Targeted runs require a separate --output-dir")
    output.mkdir(parents=True, exist_ok=True)
    xml, md = output / XML.name, output / MD.name
    preparation = output / PREPARATION.name
    preparation.write_text("", encoding="utf-8")
    env = os.environ.copy()
    env["UK_TN_PREPARATION_LOG"] = str(preparation)
    env["UK_TN_REPORT_DIR"] = str(output)
    env.pop("UK_TN_SENTENCE_CACHE_DIR", None)
    if cache_dir:
        env["UK_TN_SENTENCE_CACHE_DIR"] = cache_dir
    for stale in (xml, md, output / "normalization-results.csv", output / "candidate-results.jsonl",
                  output / "compile-profiles.json", output / "compilation-preparation.jsonl"):
        stale.unlink(missing_ok=True)
    if args.compile_jobs is not None:
        compile_env = dict(env, UK_TN_PREPARATION_LOG=str(output / "compilation-preparation.jsonl"))
        compiled = subprocess.run(
            [sys.executable, str(ROOT / "scripts/compile_profiles.py"), "--jobs", str(args.compile_jobs),
             "--cache-dir", cache_dir, "--output", str(output / "compile-profiles.json")],
            cwd=ROOT, env=compile_env)
        if compiled.returncode:
            md.write_text("Profile compilation failed; regression not run.\n", encoding="utf-8")
            return compiled.returncode
    result = subprocess.run(
        [sys.executable, "-m", "pytest", "-q", *targets, f"--junitxml={xml}"],
        cwd=ROOT, env=env,
    )
    md.write_text(render_report(xml, result.returncode, cache_dir, preparation=preparation, targets=args.target), encoding="utf-8")
    print(f"Markdown report: {md}")
    if xml.exists():
        print(f"JUnit report: {xml}")
    return result.returncode


if __name__ == "__main__":
    raise SystemExit(main())
