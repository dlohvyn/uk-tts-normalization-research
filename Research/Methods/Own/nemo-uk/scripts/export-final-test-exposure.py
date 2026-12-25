"""TEST-04B3b: reconstruct numeral fixtures, optional pinned scale payloads and regression CSV."""
import argparse
import ast
import csv
import hashlib
import json
from pathlib import Path
import re
import runpy
import subprocess
import sys
from types import SimpleNamespace
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
G = runpy.run_path(str(ROOT / "scripts/export-generator-neural-exposure.py"))
R = G["R"]
sha, private_open, emit, blob, digest = G["sha"], G["private_open"], G["emit"], G["blob"], G["digest"]
REV = G["NEURAL_REV"]
DEMO_HASH = "8277f32dae3393cb0d06a5f1a1b32405b3df64d344f2516c5d02bba0370666ca"
JOINT_HASH = "4be4bfc33b6b8750e4547efcdfa1853b230857e0f8aaf30aac6458aece3d0697"
QUAL_PATH = G["GEN_PATH"].replace("TN-Dataset-Generator-v1.0.0.zip", "TN-GEN-24-25-QUALIFICATION-v1.0.0.zip")
QUAL_SHA = "26abce0b34668f9547314ed1c98b6a23fa52fc61891584fb87bb0156079a92dc"
RUNS = {"dev10":"dev10", "scale20":"repro20a", "scale50":"scale50", "scale100":"scale100"}


def selected_scope(raw, constants, function, extra=None):
    tree = ast.parse(raw)
    nodes = []
    seen = set()
    for node in tree.body:
        if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
            name = node.targets[0].id
            if name in constants:
                nodes.append(node)
                seen.add(name)
        elif isinstance(node, ast.FunctionDef) and node.name == function:
            nodes.append(node)
            seen.add(function)
    if seen != set(constants) | {function}:
        raise ValueError("Missing fixture definitions")
    scope = {"__builtins__": {k: v for k, v in (("range",range),("enumerate",enumerate),
             ("len",len),("set",set),("sorted",sorted),("next",next))}}
    scope.update(extra or {})
    exec(compile(ast.Module(body=nodes,type_ignores=[]),"<pinned numeral fixture>","exec"),scope)
    return scope


def numeral_views(demo_raw, joint_raw):
    demo = selected_scope(demo_raw, ("NOUNS","FRAMES","VALUES","PROBES"), "examples")
    joint = selected_scope(joint_raw, ("HELD","PAIRS","PROBE_PAIRS"), "fixtures",
                           {"demo":SimpleNamespace(examples=demo["examples"],NOUNS=demo["NOUNS"])})
    specs = [
        ("demo-train",list(demo["examples"]()),3168,DEMO_HASH),
        ("demo-probe",list(demo["examples"](True)),216,None),
        ("demo-extra",list(demo["examples"](True,sorted(set(range(1,100))-set(demo["VALUES"])-set(demo["PROBES"])))),2556,None),
        ("joint-train",list(joint["fixtures"]()),13650,JOINT_HASH),
        ("joint-probe",list(joint["fixtures"](True)),336,None)]
    for label, rows, n, expected in specs:
        actual = digest(json.dumps(rows).encode())
        if len(rows)!=n or (expected is not None and actual!=expected):
            raise ValueError("Numeral fixture count/digest mismatch")
        yield label, rows, actual


def qualification(neural, dissertation):
    for path in (dissertation/QUAL_PATH, neural/"assets/TN-OWN-15C-01-Priority-A"/QUAL_PATH):
        if path.is_file() and sha(path)==QUAL_SHA:
            return path
    raise ValueError("Qualification archive unavailable")


def scale_specs(path):
    if sha(path)!=QUAL_SHA:
        raise ValueError("Qualification checksum mismatch")
    result={}
    with ZipFile(path) as z:
        for label,tag in RUNS.items():
            hashes=json.loads(z.read(tag+"-files-sha256.json"))
            raw=z.read(label+"-manifest.json")
            if digest(raw)!=hashes["manifest.json"]:
                raise ValueError("Run manifest mismatch")
            m=json.loads(raw)
            if m["membership_sha256"]!=hashes["membership.jsonl"]:
                raise ValueError("Membership identity mismatch")
            for part,spec in m["splits"].items():
                if part not in ("train","validation","dev") or spec["data_sha256"]!=hashes[f"{part}/data.jsonl"]:
                    raise ValueError("Unexpected historical split")
            if sum(x["records"] for x in m["splits"].values())!=m["records_selected"]:
                raise ValueError("Run count mismatch")
            result[label]=(hashes,m)
        if json.loads(z.read("repro20a-files-sha256.json"))!=json.loads(z.read("repro20b-files-sha256.json")):
            raise ValueError("Historical repeated run mismatch")
    return result


def source_items(path, field):
    with path.open(encoding="utf-8") as stream:
        for n,line in enumerate(stream,1):
            if not line.strip():
                continue
            row=json.loads(line)
            if row.get("reserved_split")=="test":
                raise ValueError("Reserved source")
            text=row.get(field)
            if not isinstance(text,str) or not text.strip():
                raise ValueError("Missing original text")
            item={"id":str(n),"text":text}
            for key in ("id","family","document_id","split_group_id"):
                if isinstance(row.get(key),str) and row[key]:
                    item["original_id" if key=="id" else key]=row[key]
            yield item


def csv_items(path):
    with path.open(encoding="utf-8-sig",newline="") as stream:
        reader=csv.DictReader(stream)
        if not reader.fieldnames or "input" not in reader.fieldnames:
            raise ValueError("Regression input column missing")
        for n,row in enumerate(reader,1):
            text=row["input"]
            if not isinstance(text,str) or not text.strip():
                raise ValueError("Empty regression input")
            yield {"id":str(n),"text":text}


def scale_sources(specs, dirs):
    """Only explicitly provided dirs; exact recorded payload identities."""
    found={}
    for folder in dirs:
        root=folder.resolve()
        manifest=root/"manifest.json"
        if not manifest.is_file():
            raise ValueError("Scale directory lacks manifest")
        labels=[label for label,(hashes,_) in specs.items() if sha(manifest)==hashes["manifest.json"]]
        if len(labels)!=1:
            raise ValueError("Scale directory identity unknown")
        label=labels[0]
        if label in found:
            raise ValueError("Duplicate scale directory")
        hashes,m=specs[label]
        parts={}
        for part,s in m["splits"].items():
            if not s["records"]:
                continue
            file=(root/part/"data.jsonl").resolve()
            if not file.is_relative_to(root) or sha(file)!=hashes[f"{part}/data.jsonl"]:
                raise ValueError("Scale payload mismatch")
            parts[part]=(file,s["records"],s["data_sha256"])
        found[label]=parts
    return found


def build(private, dissertation, neural, scale_dirs, regression_csv, export_name):
    base_path=private/"exposure-export-v6/exposure-ledgers.json"
    if not base_path.resolve().is_relative_to(private):
        raise ValueError("Custody escape")
    base=json.loads(base_path.read_text(encoding="utf-8"))
    if base["schema"]!="tn-exposure-ledgers-1" or base["extraction_failures"] or not base["historical_inventory_recovery_complete"]:
        raise ValueError("Expected completed historical inventory")
    if (len(base["ledgers"]),sum(x["records"] for x in base["ledgers"]))!=(142,324368):
        raise ValueError("Unexpected v6 checkpoint")
    demo_raw=blob(neural,REV,"numeral_demo.py")
    joint_raw=blob(neural,REV,"numeral_joint.py")
    views=list(numeral_views(demo_raw,joint_raw))
    specs=scale_specs(qualification(neural,dissertation))
    scales=scale_sources(specs,scale_dirs)
    dest=private/export_name
    dest.mkdir(mode=0o700)
    out=dest/"ledgers"
    out.mkdir(mode=0o700)
    ledgers=R["copy_ledgers"](base,base_path,out)
    added=[]
    for label,rows,checksum in views:
        added.append(emit(out,"b3b-"+label,"neural",
                          ({"id":str(i),"text":row[0]} for i,row in enumerate(rows,1)),
                          len(rows),checksum,{"revision":REV,"fixture":label,
                          "demo_script_sha256":digest(demo_raw),"joint_script_sha256":digest(joint_raw),
                          "digest_encoding":"json.dumps(rows).encode()"}))
    # B03 markup is an authored regression fixture, not gold TEST.
    raw=blob(neural,REV,"research/span-rich/b03/examples.txt")
    cases=[]
    for line in raw.decode("utf-8").splitlines():
        if not line.strip():
            continue
        rid,text=line.split(" ",1)
        text=re.sub(r"\[([^\[\]|]+)\|[^\[\]|]+\]",r"\1",text)
        if "[" in text or "]" in text:
            raise ValueError("Unknown markup")
        cases.append({"id":rid,"text":text})
    added.append(emit(out,"b3b-compound-probes","neural",cases,36,digest(raw),
                      {"revision":REV,"path":"research/span-rich/b03/examples.txt"}))
    regression_rows=0
    if regression_csv.is_file():
        # Only use a known pre-TEST regression run; user is custodian.
        checksum=sha(regression_csv)
        cases=list(csv_items(regression_csv))
        regression_rows=len(cases)
        added.append(emit(out,"b3b-nemo-regression","nemo",cases,len(cases),checksum,
                          {"source":"local pre-TEST normalization-results.csv","sha256":checksum}))
        if sha(regression_csv)!=checksum:
            raise ValueError("Regression file changed")
    scale_rows=0
    for label,parts in scales.items():
        for part,(file,n,checksum) in parts.items():
            added.append(emit(out,f"b3b-{label}-{part}","canonical_dev",
                              source_items(file,"text"),n,checksum,
                              {"qualification_sha256":QUAL_SHA,"run":label,"split":part,"sha256":checksum}))
            if sha(file)!=checksum:
                raise ValueError("Scale file changed")
            scale_rows+=n
    ledgers.extend(added)
    remaining_scales=sorted(set(RUNS)-set(scales))
    summary={"status":"PARTIAL_EXPOSURE_B3B","ledgers":len(ledgers),
             "exposure_rows":sum(x["records"] for x in ledgers),
             "additional_ledgers":len(added),"additional_exposure_rows":sum(x["records"] for x in added),
             "numeral_fixture_rows":sum(len(x[1]) for x in views),"compound_probe_rows":36,
             "regression_rows":regression_rows,"scale_rows":scale_rows,"scale_runs_recovered":sorted(scales),
             "scale_runs_missing":remaining_scales,"annotation_release_authorized":False}
    missing=list(base["missing"])
    missing.extend(["Historical external LilNormalizer staging source (314637 rows; pinned source hash c3368e195b601f909b50a6e5d0aa1ae98fc680146a9a89b8458adaed4c771563); source payload not included",
                    "Remaining local uk15 candidates, TN-OWN-14 pointers, other neural and deterministic fixtures, alias map; custodian inventory needed"])
    if remaining_scales:
        missing.append("Unrecovered historical scale runs: "+", ".join(remaining_scales))
    if not regression_rows:
        missing.append("NeMo pre-TEST normalization-results.csv unavailable or not supplied")
    manifest={**base,"ledgers":ledgers,"parent_manifest_sha256":sha(base_path),
              "b3b_summary":summary,"missing":missing}
    with private_open(dest/"exposure-ledgers.json") as stream:
        json.dump(manifest,stream,ensure_ascii=False,indent=2)
        stream.write("\n")
    return summary


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--dissertation-root",type=Path,required=True)
    p.add_argument("--neural-root",type=Path,required=True)
    p.add_argument("--private-dir",type=Path,required=True)
    p.add_argument("--scale-dir",type=Path,action="append",default=[])
    p.add_argument("--regression-csv",type=Path,help="Known pre-TEST regression output only")
    p.add_argument("--export-name",default="exposure-export-v7")
    a=p.parse_args()
    try:
        roots=[a.dissertation_root.resolve(),a.neural_root.resolve()]
        private=a.private_dir.resolve()
        if not private.is_dir() or not all(r.is_dir() for r in roots) or any(private.is_relative_to(r) for r in (ROOT,*roots)):
            raise ValueError("Invalid custody roots")
        if not re.fullmatch(r"exposure-export-v(?:[7-9]|[1-9][0-9]+)",a.export_name):
            raise ValueError("Invalid export name")
        # No implicit reading of potentially later outputs. Custodian supplies known pre-TEST CSV.
        regression=a.regression_csv.resolve() if a.regression_csv else private/"__no_regression_supplied__"
        if a.regression_csv and not regression.is_file():
            raise ValueError("Specified regression CSV missing")
        if a.regression_csv and regression.is_relative_to(private):
            raise ValueError("Regression must be outside TEST custody directory")
        if any(d.resolve().is_relative_to(private) for d in a.scale_dir):
            raise ValueError("Scale source must be outside TEST custody directory")
        print(json.dumps(build(private,*roots,a.scale_dir,regression,a.export_name),sort_keys=True))
        return 0
    except (OSError,ValueError,TypeError,KeyError,subprocess.SubprocessError) as exc:
        print(json.dumps({"status":"B3B_EXPORT_FAILED","error_type":type(exc).__name__}))
        return 2

if __name__=="__main__":
    sys.exit(main())
