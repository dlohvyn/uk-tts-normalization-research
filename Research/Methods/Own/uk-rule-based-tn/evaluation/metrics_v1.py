"""Uniform resolved-span and sentence metrics. No gold spans passed to engine."""
from collections import Counter, defaultdict
from .schema_v1 import preferred_text, compatible_text, require, validate_dataset
from rule_based.rule_contracts import CORE_CLASSES


def ratio(a,b):return a/b if b else None


def evaluate(rows, outputs, semantic=None, *, trace_available=True):
    validate_dataset(rows)
    semantic=semantic or {};counts=defaultdict(Counter);tot=Counter();details=[]
    for r,o in zip(rows,outputs,strict=True):
        src=r['text'];ref=preferred_text(r);gold=r['spans']
        text=o['text'];exact=text==ref;compat=compatible_text(r,text)
        tot.update(rows=1,exact=int(exact),compatible=int(compat))
        if not trace_available:
            details.append({'id':r['id'],'text':src,'actual':text,'exact':exact,'compatible':compat});continue
        cursor=0;parts=[]
        for t in o['trace']:
            a,b=t['start'],t['end'];require(cursor<=a<b<=len(src) and src[a:b]==t['original'],'invalid trace')
            require(t['status'] in ('resolved','unresolved'),'unknown trace status')
            require(t['status']!='unresolved' or t['replacement']==t['original'],'unresolved rewrite')
            parts.extend((src[cursor:a],t['replacement']));cursor=b
        require(''.join(parts)+src[cursor:]==text,'trace reconstruction mismatch')
        pred=[t for t in o['trace'] if t['status']=='resolved'];boundary={(t['start'],t['end']):t for t in pred}
        gold_bounds={(g['start'],g['end']) for g in gold};hits=gold_bounds & boundary.keys()
        tot.update(boundary_tp=len(hits),boundary_fp=len(boundary.keys()-gold_bounds),boundary_fn=len(gold_bounds-boundary.keys()),unresolved_rows=int(any(t['status']=='unresolved' for t in o['trace'])))
        flags=[];matched=set()
        for i,g in enumerate(gold):
            a,b,c=g['start'],g['end'],g['class'];k=counts[c];k['targets']+=1
            t=boundary.get((a,b));match=bool(t and (t['rule_id'] or '').split('.')[0]==c)
            sem=semantic.get(r['id'],{}).get(str(i),{});sem_ok=None
            refs=[x['text'] for x in g['targets']]
            if match:
                matched.add((a,b));k['tp']+=1
                verbal=t['replacement'] in refs;strict=t['replacement']==refs[0]
                if sem:
                    sem_ok=all((t['attributes'] or {}).get(key,object())==v for key,v in sem.items());k.update(semantic_checked=1,semantic_ok=int(sem_ok))
                success=verbal and sem_ok is not False;strict_success=strict and sem_ok is not False
                k.update(verbal_ok=int(verbal),strict_verbal_ok=int(strict),success=int(success),strict_success=int(strict_success))
                outcome='success' if success else 'semantic_error' if sem_ok is False else 'verbalization_error'
            else:
                k['fn']+=1;success=strict_success=False
                overlapping=[x for x in o['trace'] if x['start']<b and a<x['end']]
                outcome='wrong_class_or_boundary' if any(x['status']=='resolved' for x in overlapping) else 'unresolved_overlap' if overlapping else 'undetected'
            if outcome!='success':k[outcome]+=1
            flags.append({'span':g,'outcome':outcome,'matched':match,'success':success,'strict_success':strict_success,'semantic_match':sem_ok})
        for t in pred:
            if (t['start'],t['end']) not in matched:
                c=(t['rule_id'] or '').split('.')[0];require(c in CORE_CLASSES,'unknown predicted class');counts[c]['fp']+=1
        joint=compat and all(f['success'] for f in flags) and len(matched)==len(pred)
        strict_joint=exact and all(f['strict_success'] for f in flags) and len(matched)==len(pred)
        tot.update(joint=int(joint),strict_joint=int(strict_joint))
        if not gold:tot.update(preservation_rows=1,preservation_success=int(joint))
        details.append({'id':r['id'],'text':src,'actual':text,'preferred':ref,'exact':exact,'compatible':compat,'joint':joint,'strict_joint':strict_joint,'flags':flags,'trace':o['trace']})
    def metrics(k):
        return {**{f:k[f] for f in ('targets','tp','fp','fn','success','strict_success','verbal_ok','strict_verbal_ok','semantic_checked','semantic_ok','wrong_class_or_boundary','unresolved_overlap','undetected','semantic_error','verbalization_error')},'precision':ratio(k['tp'],k['tp']+k['fp']),'recall':ratio(k['tp'],k['targets']),'f1':ratio(2*k['tp'],2*k['tp']+k['fp']+k['fn']),'span_e2e':ratio(k['success'],k['targets']),'strict_span_e2e':ratio(k['strict_success'],k['targets']),'conditional_verbalization':ratio(k['verbal_ok'],k['tp']),'conditional_semantic':ratio(k['semantic_ok'],k['semantic_checked'])}
    report={'overall':{**tot,'exact_match':ratio(tot['exact'],tot['rows']),'compatible_text_rate':ratio(tot['compatible'],tot['rows'])}}
    if trace_available:
        micro=sum(counts.values(),Counter());report['classes']={c:metrics(counts[c]) for c in sorted(CORE_CLASSES)};report['micro']=metrics(micro)
        report['overall'].update(joint_success=ratio(tot['joint'],tot['rows']),strict_joint_success=ratio(tot['strict_joint'],tot['rows']),preservation_rate=ratio(tot['preservation_success'],tot['preservation_rows']),unresolved_rate=ratio(tot['unresolved_rows'],tot['rows']),boundary_precision=ratio(tot['boundary_tp'],tot['boundary_tp']+tot['boundary_fp']),boundary_recall=ratio(tot['boundary_tp'],tot['boundary_tp']+tot['boundary_fn']),boundary_f1=ratio(2*tot['boundary_tp'],2*tot['boundary_tp']+tot['boundary_fp']+tot['boundary_fn']),classification_given_boundary=ratio(micro['tp'],tot['boundary_tp']))
    return report,details
