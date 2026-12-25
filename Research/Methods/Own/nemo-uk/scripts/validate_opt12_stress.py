"""OPT-12A: hand-authored API stress equivalence, not linguistic gold or TEST."""
import argparse
from dataclasses import asdict
import json
from pathlib import Path
import subprocess
import sys

from compare_core_dev import ROOT, SCOPE, checked_inputs, sha, load, write
from benchmark_core_dev_comparison import expected
from comparison_metrics import digest, decision_digest, compare_records
from validate_opt11 import PROFILES, verify_environment


def cases():
    rows=[]
    def add(name,text,locale="uk-UA",locks=()):
        rows.append({"id":name,"text":text,"locale":locale,"locks":[
            {"start":a,"end":b,"surface":text[a:b]} for a,b in locks]})
    add("empty","")
    add("whitespace","  ")
    add("plain","Це звичайне речення без числових виразів.")
    add("integer-offset-a","На полиці 37 книжок.")
    add("integer-offset-b","37 книжок залишили на полиці.")
    add("integer-offset-c","У читальній залі залишилося 37 книжок.")
    add("repeated","37 книжок; 37 зошитів; 37 олівців.")
    add("locale-uk","Дата: 04/05/2026.", "uk-UA")
    add("locale-gb","Дата: 04/05/2026.", "en-GB")
    add("locale-us","Дата: 04/05/2026.", "en-US")
    add("locale-return","Дата: 04/05/2026.", "uk-UA")
    add("clock","Зустріч о 14:35.")
    add("duration","Тривалість 2:45, формат — хвилини і секунди.")
    add("decimal","Маса 3,25 кг.")
    add("grouped","Сума 12\u202f345,67 грн.")
    add("mixed","Порівняйте 7/9 і 12:30.")
    add("structural","Артикул AX-704, v4.18.7, test42@example.org; 25 книжок.")
    add("locked-full","25 книжок; 42 зошити.",locks=((0,2),))
    add("locked-partial","25 книжок; 42 зошити.",locks=((1,2),))
    add("locked-unicode","😀 «0428»; 25 книжок.",locks=((3,7),))
    add("unlocked","25 книжок; 42 зошити.")
    add("longer","У читальній залі бібліотеки " + "після завершення заняття "*6
        +"залишилося 37 книжок і 12 зошитів.")
    return rows


def fingerprint_result(r,logical,semantic,row):
    if r.initial_analysis is None or r.analysis is None:
        raise ValueError("Missing analysis")
    if any(t.get("reason")=="hybrid_provider_error" for t in r.trace):
        raise ValueError("Provider error on "+row["id"])
    for lock in row["locks"]:
        if not any((p.start,p.end,p.surface,p.source)==(lock["start"],lock["end"],lock["surface"],"caller")
                   for p in r.protected_spans):
            raise ValueError("Caller lock missing")
    from uk_tn_runtime.protection import verify_protected_selection
    from nemo_text_processing.text_normalization.uk.contextual_selection import SelectionResult
    if r.protected_spans:
        verify_protected_selection(r.analysis,SelectionResult(r.text,r.decisions),r.protected_spans)
    return {"id":row["id"],"output_sha256":digest(r.text),"decision_sha256":decision_digest(r),
            "initial_analysis":digest(asdict(r.initial_analysis)),
            "final_analysis":digest(asdict(r.analysis)),
            "semantic_scores":digest(semantic),"scores":list(logical)}


def worker(a,meta):
    from uk_tn_runtime import HybridRuntime,RuntimeConfig
    identity=verify_environment(meta)
    logical,semantic=[],[]
    def observe(key,s):
        logical.append({"key":digest(key),**asdict(s)})
    engine=HybridRuntime(RuntimeConfig(**meta["config"],optimization_profile=a.profile),
                         score_observer=observe)
    original=engine.providers.semantic
    def observed(record):
        s=original(record)
        semantic.append({"key":digest(record),"scores":s})
        return s
    engine.providers.semantic=observed
    rows=cases()
    passes=[]
    for iteration in range(2):
        records=[]
        for row in rows:
            logical.clear()
            semantic.clear()
            r=engine.normalize(row["text"],format_locale=row["locale"],
                               protected_spans=row["locks"],include_analysis=True)
            records.append(fingerprint_result(r,logical,semantic,row))
        passes.append(records)
    if passes[0]!=passes[1]:
        raise ValueError("Repeated stress request drift")
    # Invalid inputs must be rejected before model invocation.
    rejected=0
    for text,locks in (("25",[{"start":0,"end":2,"surface":"42"}]),
                       ("25",[{"start":0,"end":2,"surface":"25"},{"start":1,"end":2,"surface":"5"}]),
                       ("а"*4097,[])):
        try:
            engine.normalize(text,protected_spans=locks)
        except ValueError:
            rejected+=1
        else:
            raise ValueError("Invalid input accepted")
    batch=engine.providers._batcher
    report={"profile":a.profile,"identity":identity,"scope":"HAND_AUTHORED_API_STRESS_NOT_TEST",
            "cases":len(rows),"case_manifest_sha256":digest(rows),"validation":passes[0],
            "repeated_exact":True,"invalid_rejected":rejected,
            "batch_fallbacks":batch.stats()["fallbacks"] if batch else 0}
    write(a.worker_output,report)
    print(json.dumps({k:v for k,v in report.items() if k not in ("validation","identity")},sort_keys=True),flush=True)


def gate(base,other):
    if base["identity"]!=other["identity"] or base["case_manifest_sha256"]!=other["case_manifest_sha256"]:
        raise ValueError("Stress identity mismatch")
    aa,bb=base["validation"],other["validation"]
    checks=compare_records(aa,bb)
    extra={k:sum(x[k]!=y[k] for x,y in zip(aa,bb,strict=True)) for k in
           ("initial_analysis","final_analysis","semantic_scores")}
    # Unlike the main CAL gate, stress cases may not invoke PLL.
    # Do not claim score coverage if none was exercised.
    equivalent=not any(checks[k] for k in ("output_mismatches","decision_or_rank_mismatches",
                   "scorer_inventory_mismatches","score_failures","provider_errors"))
    passed=(equivalent and not any(extra.values()) and other["invalid_rejected"]==3
            and other["repeated_exact"] and other["batch_fallbacks"]==0)
    return {"passed":passed,"score_checks":checks,"analysis_semantic_mismatches":extra,
            "invalid_rejected":other["invalid_rejected"]}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--directory",type=Path,default=ROOT/"outputs/m06b-dev-calibration-v1")
    p.add_argument("--profile",choices=PROFILES,help=argparse.SUPPRESS)
    p.add_argument("--worker-output",type=Path,help=argparse.SUPPRESS)
    a=p.parse_args()
    a.directory=a.directory.resolve()
    if not a.directory.is_relative_to((ROOT/"outputs").resolve()):
        p.error("Use DEV output directory")
    manifest,inputs=checked_inputs(a.directory)
    meta,_=expected(a.directory,"H1",manifest,inputs)
    if a.profile:
        if not a.worker_output or a.worker_output.resolve().parent!=a.directory:
            p.error("Invalid worker path")
        worker(a,meta)
        return
    verify_environment(meta)
    index=1
    while any(a.directory.glob(f"opt12-stress-{index:02d}*")):
        index+=1
    prefix=f"opt12-stress-{index:02d}"
    reports={}
    for profile in PROFILES:
        path=a.directory/(prefix+"-"+profile+".json")
        subprocess.run([sys.executable,str(Path(__file__).resolve()),"--directory",str(a.directory),
                        "--profile",profile,"--worker-output",str(path)],check=True)
        reports[profile]=load(path)
    checks={v:gate(reports["h1"],reports[v]) for v in PROFILES}
    passed=all(c["passed"] for c in checks.values())
    result={"status":"OPT12_STRESS_EQUIVALENT" if passed else "OPT12_STRESS_REJECTED",
            "scope":"HAND_AUTHORED_API_STRESS_NOT_TEST","cases":len(cases()),"profiles":list(PROFILES),
            "checks":checks,"case_manifest_sha256":digest(cases()),"identity":reports["h1"]["identity"]}
    path=a.directory/(prefix+".json")
    write(path,result)
    print(json.dumps({k:v for k,v in result.items() if k!="identity"}|{"report":str(path)},sort_keys=True))
    if not passed:
        raise SystemExit(1)


if __name__=="__main__":
    main()
