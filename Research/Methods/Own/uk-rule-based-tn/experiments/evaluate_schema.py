"""Run schema-v1 engineering data without using annotated spans as engine inputs.
Usage: python experiments/evaluate_schema.py RECORDS.jsonl --output report.json
For sentence-to-sentence methods, supply --predictions predictions.jsonl with
{id,text} rows; no span metrics are fabricated. Manifest/provenance review is
still required before using any dataset as validated gold.
"""
import argparse,json,sys
from pathlib import Path
from dataclasses import asdict
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from evaluation.schema_v1 import validate_dataset
from evaluation.metrics_v1 import evaluate
from rule_based import core_normalizer
from rule_based.locales import LOCALES

def read(path):return [json.loads(x) for x in path.read_text().splitlines() if x.strip()]

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('dataset',type=Path);p.add_argument('--output',type=Path,required=True);p.add_argument('--details',type=Path);p.add_argument('--semantic',type=Path);p.add_argument('--locale',choices=sorted(LOCALES),default='uk-UA');p.add_argument('--punctuation-policy',choices=('preserve_terminal','legacy'),default='preserve_terminal');p.add_argument('--predictions',type=Path);args=p.parse_args()
    rows=validate_dataset(read(args.dataset));sem=json.loads(args.semantic.read_text()) if args.semantic else {}
    if args.predictions:
        predictions=read(args.predictions);by={r['id']:r['text'] for r in predictions}
        if len(by)!=len(predictions) or set(by)!={r['id'] for r in rows} or not all(isinstance(t,str) for t in by.values()):raise ValueError('predictions must have exactly one text per dataset record ID')
        outputs=[{'text':by[r['id']]} for r in rows]
    else:
        # Record-level input locale comes from external configuration or
        # provenance metadata, NEVER from gold per-span locale labels.
        ns={};outputs=[]
        for r in rows:
            source=r.get('source');loc=source.get('input_locale',args.locale) if isinstance(source,dict) else args.locale
            if loc not in LOCALES:raise ValueError('unsupported record input locale')
            if loc not in ns:ns[loc]=core_normalizer(loc,punctuation_policy=args.punctuation_policy)
            outputs.append(asdict(ns[loc].normalize(r['text'])))
    report,details=evaluate(rows,outputs,sem,trace_available=not args.predictions)
    report['scope']={'dataset':str(args.dataset),'reference_status':'as provided; evaluator does not certify linguistic validity','input_locale_default':args.locale,'punctuation_policy':args.punctuation_policy if not args.predictions else None,'alternative_assumption':'explicit independent targets; dependent alternatives not supported','semantic_fields':'sidecar only','trace_metrics':not bool(args.predictions)}
    args.output.write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n')
    if args.details:args.details.write_text(''.join(json.dumps(x,ensure_ascii=False)+'\n' for x in details))
if __name__=='__main__':main()
