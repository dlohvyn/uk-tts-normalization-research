"""EXP-05: Measure real software extensibility evidence from repository commits.

Inspects pinned NeMo-UK extension commits (P1.2, P1.3, P2.1, P2.2, P2.3) via
git show --numstat and summarizes declarative vs code vs grammar/test files
across UK-Rule-Based-TN and NeMo-UK.
"""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
GIT = "/opt/homebrew/bin/git"


def _numstat(repo: Path, rev: str) -> dict:
    raw = subprocess.check_output(
        [GIT, "-C", str(repo), "show", "--numstat", "--format=%H|%s", rev],
        text=True,
    ).splitlines()
    sha, subject = raw[0].split("|", 1)
    files = []
    ins_tot = del_tot = 0
    cats = {"code": 0, "grammar_or_data": 0, "tests": 0, "docs": 0, "scripts": 0}
    loc_cats = {"code": 0, "grammar_or_data": 0, "tests": 0, "docs": 0, "scripts": 0}
    for line in raw[1:]:
        if not line.strip():
            continue
        a, d, path = line.split("\t", 2)
        ai = int(a) if a.isdigit() else 0
        di = int(d) if d.isdigit() else 0
        ins_tot += ai
        del_tot += di
        if path.startswith("docs/"):
            cat = "docs"
        elif path.startswith("tests/"):
            cat = "tests"
        elif path.startswith("scripts/"):
            cat = "scripts"
        elif path.endswith((".tsv", ".json")) or path.startswith("uk/taggers/") or path.startswith("uk/verbalizers/"):
            cat = "grammar_or_data"
        else:
            cat = "code"
        cats[cat] += 1
        loc_cats[cat] += ai + di
        files.append({"path": path, "insertions": ai, "deletions": di, "category": cat})
    return {
        "commit": sha[:7],
        "subject": subject,
        "files_changed": len(files),
        "insertions": ins_tot,
        "deletions": del_tot,
        "files_by_category": cats,
        "churn_by_category": loc_cats,
        "files": files,
    }


def main() -> None:
    nemo = REPO_ROOT / "Research/Methods/Own/nemo-uk"
    rb = REPO_ROOT / "Research/Methods/Own/uk-rule-based-tn"
    cc = REPO_ROOT / "Research/Methods/Own/uk-custom-cascade-tn"

    commits = [
        ("P1.2 (temporal/digit context)", "8acdf8c"),
        ("P1.3 (compound quantities)", "9895d34"),
        ("P2.1 (Extension MEASURE)", "499944e"),
        ("P2.2 (Extension MATH)", "49c2a1d"),
        ("P2.3 (WFST expressions & identifiers)", "9c67635"),
    ]
    ext_records = []
    for label, rev in commits:
        info = _numstat(nemo, rev)
        info["scenario"] = label
        ext_records.append(info)
        print(f"{label:38s} {info['commit']}  files={info['files_changed']:2d}  +{info['insertions']:4d}/-{info['deletions']:2d}  cats={info['files_by_category']}")

    # Architectural inventory counts
    rb_res = sorted((rb / "rule_based/resources").glob("*.json"))
    rb_py = sorted((rb / "rule_based").rglob("*.py"))
    nemo_uk_py = sorted((nemo / "uk").rglob("*.py"))
    nemo_uk_tsv = sorted((nemo / "uk/data").rglob("*.tsv"))
    nemo_rt_py = sorted((nemo / "runtime/src").rglob("*.py"))
    cc_py = sorted((cc / "src").rglob("*.py"))
    cc_json = sorted((cc / "src").rglob("*.json"))
    inv = {
        "uk_rule_based_tn": {"python_files": len(rb_py), "json_resource_files": len(rb_res)},
        "nemo_uk": {"uk_grammar_py": len(nemo_uk_py), "uk_data_tsv": len(nemo_uk_tsv), "runtime_py": len(nemo_rt_py)},
        "uk_custom_cascade_tn": {"python_files": len(cc_py), "json_resource_files": len(cc_json)},
    }
    print("Inventory:", json.dumps(inv, indent=2))

    out_dir = REPO_ROOT / "Research/Experiments/runs/exp05_extensibility"
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "report.json").write_text(
        json.dumps({"nemo_uk_extension_commits": ext_records, "inventory": inv}, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )


if __name__ == "__main__":
    main()
