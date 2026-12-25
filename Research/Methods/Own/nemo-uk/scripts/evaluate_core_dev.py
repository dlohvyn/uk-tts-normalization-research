"""Actual packaged runtime evaluation on provisional Core DEV.

Default calibration only; no tuning or model fitting. Use --split
validation only after the policy is fixed and annotations approved.
Caller locks are inference metadata; all other labels remain gold.
"""
import argparse
from collections import Counter,defaultdict
from dataclasses import asdict
import hashlib
import json
from pathlib import Path

from validate_protection_dev import read,expected_outputs,ROOT
from audit_core_coverage import CLASSES
from run_tests import revision
from uk_tn_runtime.runtime import HybridRuntime,RuntimeConfig,LocalProviders,ProvenanceCache
from uk_tn_runtime.protection import intersects,verify_protected_selection
from nemo_text_processing.text_normalization.uk.contextual_selection import _interpretation
from nemo_text_processing.text_normalization.uk.graph_utils import fingerprint

CONFIGS={
    "rules":("rules",None,0.,True),
    "hybrid_none":("hybrid_pll","none",0.,True),
    "hybrid_hard":("hybrid_spacy_pll","hard",0.,True),
    "hybrid_soft4":("hybrid_spacy_pll","soft",4.,True),
    "hybrid_hard_no_auto":("hybrid_spacy_pll","hard",0.,False),
    "hybrid_hard_evidence":("hybrid_spacy_pll","hard",0.,True),
    "hybrid_soft4_evidence":("hybrid_spacy_pll","soft",4.,True),
    "hybrid_hard_agreement":("hybrid_spacy_pll","hard",0.,True),
    "hybrid_hard_temporal":("hybrid_spacy_pll","hard",0.,True),
    "hybrid_hard_composition":("hybrid_spacy_pll","hard",0.,True),
    "hybrid_hard_numeric":("hybrid_spacy_pll","hard",0.,True),
    "hybrid_hard_real":("hybrid_spacy_pll","hard",0.,True),
    "hybrid_hard_lex":("hybrid_spacy_pll","hard",0.,True),
}


def overlap(a,b,c,d):
    return a<d and c<b


def evaluate(row,result):
    analysis=result.analysis
    if analysis is None or analysis.text!=row["text"]:
        raise ValueError("Missing or mismatched original analysis")
    verify_protected_selection(analysis,result,result.protected_spans)
    initial=getattr(result,"initial_analysis",None) or analysis
    primary=next(p for p in initial.paths if p.primary)
    by_id={a.alternative_id:a for a in analysis.alternatives}
    edits=[]
    for d in result.decisions:
        if d.choice is not None:
            a=by_id[d.choice.alternative_id]
            edits.append({"start":a.span.start,"end":a.span.end,
                          "reading":(*_interpretation(a),a.candidates[d.choice.candidate_index].text)})
    extra=[e for e in edits if not any(
        (e["start"],e["end"])==(t["start"],t["end"]) for t in row["targets"])]
    # Keep the legacy extra_edits count for comparability. Distinguish
    # edits outside every target from boundary mismatches inside targets.
    unrelated=[e for e in extra if not any(overlap(e["start"],e["end"],t["start"],t["end"]) for t in row["targets"])]
    traces={(t["start"],t["end"]):t for t in result.trace}
    targets=[]
    for t in row["targets"]:
        start,end=t["start"],t["end"]
        accepted={(v["class"],v.get("interpretation"),v["text"]) for v in t.get("accepted",[])}
        candidates={(*_interpretation(a),c.text) for a in initial.alternatives
                    if (a.span.start,a.span.end)==(start,end) for c in a.candidates}
        final_candidates={(*_interpretation(a),c.text) for a in analysis.alternatives
                    if (a.span.start,a.span.end)==(start,end) for c in a.candidates}
        touching=[e for e in edits if overlap(start,end,e["start"],e["end"])]
        exact=next((e["reading"] for e in touching if (e["start"],e["end"])==(start,end)),None)
        trace=traces.get((start,end),{})
        # Retention only for targets with a traced, chosen semantic group
        # containing at least one accepted reading before filtering.
        label=trace.get("semantic_label")
        group_accepted={v[2] for v in accepted if
                        (v[0]+"/"+v[1] if v[0]=="DURATION" and v[1] else v[0])==label}
        retention=None
        if group_accepted.intersection(trace.get("original_candidates",[])) and "retained_candidates" in trace:
            retention=bool(group_accepted.intersection(trace["retained_candidates"]))
        targets.append({"start":start,"end":end,"surface":t["surface"],
            "action":t["action"],"class":t["semantic_class"],"features":t.get("features"),
            "reason":t.get("protection_reason"),"accepted":t.get("accepted",[]),
            "primary_boundary":any((s.start,s.end)==(start,end) for s in primary.spans),
            "effective_boundary":any((d.span.start,d.span.end)==(start,end) for d in result.decisions),
            "class_mode_available":bool({v[:2] for v in accepted}&{v[:2] for v in candidates}),
            "candidate_available":bool(accepted&candidates),
            "final_candidate_available":bool(accepted&final_candidates),
            "chosen_group_retained":retention,"selected":exact,"correct":exact in accepted,
            "preserved":not touching,"protection_overlap":intersects(start,end,result.protected_spans),
            "exact_protection":any((s.start,s.end)==(start,end) for s in result.protected_spans),
            "trace_reason":trace.get("reason"),"semantic_source":trace.get("semantic_source"),"semantic_label":trace.get("semantic_label")})
    return {"id":row["id"],"split":row["split"],"group":row.get("group","protection"),
            "review_status":row["review_status"],"input":row["text"],"output":result.text,
            "expected":row["accepted_outputs"],"exact_sentence":result.text in row["accepted_outputs"],
            "targets":targets,"extra_edits":extra,"unrelated_edits":unrelated,"protected_spans":[asdict(s) for s in result.protected_spans],
            "trace":result.trace,"temporal_realizations":getattr(result,"temporal_realizations",()),"compound_compositions":getattr(result,"compound_compositions",()),"numeric_resolutions":getattr(result,"numeric_resolutions",()),"quantity_realizations":getattr(result,"quantity_realizations",()),"lexical_resolutions":getattr(result,"lexical_resolutions",()),"seconds_including_lazy_setup":result.seconds}


def ratio(n,d):
    return {"numerator":n,"denominator":d,"value":n/d if d else None}


def summarize(records):
    targets=[t for r in records for t in r["targets"]]
    normal=[t for t in targets if t["action"]=="NORMALIZE"]
    keep=[t for t in targets if t["action"]=="KEEP"]
    defer=[t for t in targets if t["action"]=="DEFER"]
    caller=[t for t in keep if t["reason"]=="caller_lock"]
    retained=[t for t in normal if t["chosen_group_retained"] is not None]
    selected=[t for t in normal if t["selected"] is not None]
    mixed=[r for r in records if any(t["action"]=="NORMALIZE" for t in r["targets"])
           and any(t["action"]!="NORMALIZE" for t in r["targets"])]
    return {"records":len(records),"targets":len(targets),
        "exact_sentence":ratio(sum(r["exact_sentence"] for r in records),len(records)),
        "normalizable_span_success":ratio(sum(t["correct"] for t in normal),len(normal)),
        "primary_boundary_recall":ratio(sum(t["primary_boundary"] for t in normal),len(normal)),
        "effective_boundary_recall":ratio(sum(t.get("effective_boundary",t["primary_boundary"]) for t in normal),len(normal)),
        "compound_compositions":sum(len(r.get("compound_compositions",())) for r in records),
        "numeric_resolutions":sum(len(r.get("numeric_resolutions",())) for r in records),
        "quantity_realizations":sum(len(r.get("quantity_realizations",())) for r in records),
        "lexical_resolutions":sum(len(r.get("lexical_resolutions",())) for r in records),
        "class_mode_recall":ratio(sum(t["class_mode_available"] for t in normal),len(normal)),
        "pre_filter_candidate_recall":ratio(sum(t["candidate_available"] for t in normal),len(normal)),
        "final_candidate_recall":ratio(sum(t.get("final_candidate_available",t["candidate_available"]) for t in normal),len(normal)),
        "temporal_realizations":sum(len(r.get("temporal_realizations",())) for r in records),
        "chosen_group_candidate_retention":ratio(sum(t["chosen_group_retained"] for t in retained),len(retained)),
        "selection_coverage":ratio(len(selected),len(normal)),
        "selective_accuracy":ratio(sum(t["correct"] for t in selected),len(selected)),
        "keep_copy_success":ratio(sum(t["preserved"] for t in keep),len(keep)),
        "defer_copy_success":ratio(sum(t["preserved"] for t in defer),len(defer)),
        "caller_lock_violations":ratio(sum(not t["preserved"] for t in caller),len(caller)),
        "false_protection":ratio(sum(t["protection_overlap"] for t in normal),len(normal)),
        "mixed_sentence_accuracy":ratio(sum(r["exact_sentence"] for r in mixed),len(mixed)),
        "extra_edits":sum(len(r["extra_edits"]) for r in records),
        "unrelated_edits":sum(len(r.get("unrelated_edits",[])) for r in records),
        "available_but_incorrect_by_reason":dict(Counter(t["trace_reason"] or "no_trace" for t in normal if t["candidate_available"] and not t["correct"])),
        "logical_masked_rows":sum(t["masked_rows"] for r in records for t in r["trace"]),
        "keep_by_reason":{reason:ratio(sum(t["preserved"] for t in keep if t["reason"]==reason),
            sum(t["reason"]==reason for t in keep)) for reason in sorted({t["reason"] for t in keep})}}


def summarize_classes(records):
    result={}
    for kind in CLASSES:
        targets=[t for r in records for t in r["targets"] if t["class"]==kind]
        normal=[t for t in targets if t["action"]=="NORMALIZE"]
        keep=[t for t in targets if t["action"]=="KEEP"]
        defer=[t for t in targets if t["action"]=="DEFER"]
        result[kind]={"normalizable_span_success":ratio(sum(t["correct"] for t in normal),len(normal)),
                      "pre_filter_candidate_recall":ratio(sum(t["candidate_available"] for t in normal),len(normal)),
                      "final_candidate_recall":ratio(sum(t.get("final_candidate_available",t["candidate_available"]) for t in normal),len(normal)),
                      "effective_boundary_recall":ratio(sum(t.get("effective_boundary",t["primary_boundary"]) for t in normal),len(normal)),
                      "keep_copy_success":ratio(sum(t["preserved"] for t in keep),len(keep)),
                      "defer_copy_success":ratio(sum(t["preserved"] for t in defer),len(defer))}
    return result


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--cache-dir",required=True)
    p.add_argument("--semantic-head",default=str(ROOT/".cache/semantic-head-v2.json"))
    p.add_argument("--device",choices=("auto","cpu","mps","cuda"),default="auto")
    p.add_argument("--dataset",choices=("original","balanced","all"),default="original")
    p.add_argument("--release-manifest",type=Path,help="Authorized v0.2 freeze manifest; fixed all-class protocol")
    p.add_argument("--split",choices=("calibration","validation"),default="calibration")
    p.add_argument("--config",action="append",choices=tuple(CONFIGS))
    p.add_argument("--allow-provisional-validation",action="store_true",
                   help="Explicit diagnostic override; not a frozen validation result")
    p.add_argument("--output",type=Path)
    a=p.parse_args()
    paths=[ROOT/"data"/n for n in ("core-context-dev-v01.jsonl","protection-context-dev-v01.jsonl")]
    if a.dataset=="balanced":
        paths=[ROOT/"data/core-balanced-dev-v01.jsonl"]
    elif a.dataset=="all":
        paths.append(ROOT/"data/core-balanced-dev-v01.jsonl")
    release=None
    if a.release_manifest:
        from freeze_core_dev import verify_manifest, CONFIGS as FROZEN_CONFIGS
        if a.dataset!="all" or tuple(a.config or ())!=FROZEN_CONFIGS or a.allow_provisional_validation:
            p.error("Frozen protocol requires --dataset all --config rules --config hybrid_hard_lex and no provisional override")
        if a.output is None:
            p.error("Frozen protocol requires explicit distinct --output")
        if a.output.exists():
            p.error("Frozen evaluation output exists; do not overwrite")
        release=json.loads(a.release_manifest.read_text(encoding="utf-8"))
        paths=verify_manifest(release,Path(a.semantic_head),a.device)
    rows=[r for path in paths for r in read(path) if r["split"]==a.split]
    if not rows or len({r["id"] for r in rows})!=len(rows):
        p.error("Nonempty unique record IDs required")
    for r in rows:
        if expected_outputs(r)!=set(r["accepted_outputs"]):
            p.error("Invalid draft annotations: "+r["id"])
    provisional=any(r["review_status"]!="reviewed" for r in rows)
    if a.split=="validation" and provisional and release is None and not a.allow_provisional_validation:
        p.error("Validation annotations are provisional; review and freeze before evaluating")
    names=a.config or ["rules","hybrid_none","hybrid_hard","hybrid_soft4"]
    providers=LocalProviders(RuntimeConfig(mode="hybrid_pll",semantic_head_path=a.semantic_head,device=a.device)) if any(CONFIGS[n][0].startswith("hybrid_") for n in names) else None
    provenance=ProvenanceCache()
    report={"scope":"CONTEXTUAL_DEV_DIAGNOSTIC_NOT_INDEPENDENT_TEST",
        "revision":revision(ROOT),"grammar_fingerprint":fingerprint(),"split":a.split,
        "provisional":provisional,"dataset":a.dataset,"dataset_hashes":{p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in paths},
        "release_authorized":release is not None,"release_manifest_sha256":hashlib.sha256(a.release_manifest.read_bytes()).hexdigest() if release else None,
        "strategies":{},"limitations":"Separate runtime calls; setup and cache state differ. Logical workload only. Copy does not establish correct decision reason; chosen-group retention conditional on trace."}
    if release:
        report["scope"]="FROZEN_DEV_V02_NOT_INDEPENDENT_TEST"
        report["annotation_status"]="author_authorized_AI_assisted_review"
        # Keep source-row review_status and provisional flag truthful.
        # Authorization is a distinct, auditable protocol status.
        report["frozen_identity"]=release["identity"]
    for name in names:
        mode,policy,penalty,auto=CONFIGS[name]
        integer_evidence=name.endswith(('_evidence','_agreement','_temporal','_composition','_numeric','_real','_lex'))
        morphology_strategy='agreement' if name.endswith(('_agreement','_temporal','_composition','_numeric','_real','_lex')) else 'dependency'
        temporal_realization=name.endswith(('_temporal','_composition','_numeric','_real','_lex'))
        compound_composition=name.endswith(('_composition','_numeric','_real','_lex'))
        numeric_context=name.endswith(('_numeric','_real','_lex'))
        quantity_realization=name.endswith(('_real','_lex'))
        lexical_context=name.endswith('_lex')
        runtime=HybridRuntime(RuntimeConfig(mode=mode,device=a.device,cache_dir=a.cache_dir,
            semantic_head_path=a.semantic_head if mode.startswith("hybrid_") else None,
            morphology_policy=policy,morphology_penalty=penalty,structural_protection=auto,integer_evidence=integer_evidence,morphology_strategy=morphology_strategy,temporal_realization=temporal_realization,compound_composition=compound_composition,numeric_context=numeric_context,quantity_realization=quantity_realization,lexical_context=lexical_context),
            providers=providers,provenance=provenance)
        results=[]
        for row in rows:
            result=runtime.normalize(row["text"],format_locale=row.get("format_locale"),
                protected_spans=row.get("protection_input",[]),include_analysis=True)
            results.append(evaluate(row,result))
        groups=defaultdict(list)
        for r in results:
            groups[r["group"]].append(r)
        metrics=summarize(results)
        report["strategies"][name]={"config":{"mode":mode,"policy":policy,"penalty":penalty,"structural_protection":auto,"integer_evidence":integer_evidence,"morphology_strategy":morphology_strategy,"temporal_realization":temporal_realization,"compound_composition":compound_composition,"numeric_context":numeric_context,"quantity_realization":quantity_realization,"lexical_context":lexical_context},
            "metrics":metrics,"by_class":summarize_classes(results),"by_group":{g:summarize(v) for g,v in groups.items()},"records":results}
        print(name,metrics["normalizable_span_success"],metrics["exact_sentence"],flush=True)
    if release:
        from freeze_core_dev import verify_manifest
        verify_manifest(release,Path(a.semantic_head),a.device)
    report["providers"]=providers.metadata if providers else {}
    report["provenance"]=provenance.stats()
    prefix="core-dev" if a.dataset=="original" else "core-dev-"+a.dataset
    out=a.output or ROOT/"outputs"/f"{prefix}-{a.split}-evaluation.json"
    out.parent.mkdir(parents=True,exist_ok=True)
    out.write_text(json.dumps(report,ensure_ascii=False,indent=2,allow_nan=False)+"\n",encoding="utf-8")
    print(out)


if __name__=="__main__":
    main()
