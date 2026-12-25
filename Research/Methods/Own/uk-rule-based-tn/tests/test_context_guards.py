"""RB-07.5.1: bounded context, hard regions and prevalidation invariants."""
import unittest
from dataclasses import replace
from rule_based import Normalizer, GuardConfig, ContextView, ProtectedRegion, RuleRegistry, SelectionConfig
from rule_based.rules import DEFAULT_REGISTRY
from test_candidate_execution import rule

class ContextGuardTests(unittest.TestCase):
    def n(self, registry=None, protect=True, guards=GuardConfig(), strategy='greedy_priority'):
        return Normalizer(strategy='candidate', registry=registry, protect_envelopes=protect,
                          guards=guards, selection=SelectionConfig(strategy))

    def test_unicode_offsets(self):
        s='🦉 П’ять, 125 кг.'; a=s.index('125')
        v=ContextView(s,a,a+3,'uk-UA')
        self.assertEqual(v.original,'125')
        self.assertEqual([t.text for t in v.left_tokens],['🦉','П’ять',','])
        self.assertEqual([t.text for t in v.right_tokens],['кг','.'])
        for t in (*v.left_tokens,*v.right_tokens): self.assertEqual(s[t.start:t.end],t.text)

    def test_bounded_context(self):
        v=ContextView('abc 5 def',4,5,'uk-UA',2)
        self.assertEqual((v.left,v.right),('c ',' d'))
        self.assertEqual(ContextView('5',0,1,'uk-UA',0).left_tokens,())

    def test_invalid_configuration(self):
        with self.assertRaises(ValueError): GuardConfig(window=-1)
        with self.assertRaises(ValueError): ContextView('x',0,2,'uk-UA')
        with self.assertRaises(TypeError): GuardConfig(prevalidate=1)
        with self.assertRaises(TypeError): GuardConfig(region_finders=(None,))
        with self.assertRaises(ValueError): Normalizer(guards=GuardConfig())

    def test_slash_tail_all_strategies(self):
        for strategy in ('greedy_priority','longest_match','specificity','weighted_interval'):
            for protect in (True,False):
                for raw in ('1/abc','−2⁄кг','4∕xyz','1/abc/2'):
                    with self.subTest(strategy=strategy,protect=protect,raw=raw):
                        r=self.n(protect=protect,strategy=strategy).inspect_candidates(raw)
                        self.assertEqual(r.result.text,raw)
                        self.assertEqual([(t.original,t.status,t.reason) for t in r.result.trace],
                                         [(raw,'unresolved','unsupported_slash_tail')])
                        self.assertFalse(any(d.disposition=='selected' for d in r.decisions))

    def test_independent_region_and_plain_text(self):
        r=self.n(protect=False).normalize('Значення 1/abc; маса 5 кг.')
        self.assertEqual(r.text,'Значення 1/abc; маса п’ять кілограмів.')
        self.assertEqual([t.status for t in r.trace],['unresolved','resolved'])
        self.assertEqual(self.n().normalize('Текст без чисел.').trace,())

    def test_hard_region_with_no_candidate(self):
        r=self.n(RuleRegistry(),False).normalize('1/abc')
        self.assertEqual(r.trace[0].reason,'unsupported_slash_tail')

    def test_merge_overlapping_regions(self):
        cfg=GuardConfig(region_finders=(lambda t,l:(ProtectedRegion(0,3,'a'),ProtectedRegion(2,5,'b'),ProtectedRegion(5,6,'c')),))
        r=self.n(RuleRegistry(),False,cfg).normalize('abcdef')
        self.assertEqual([(x.start,x.end,x.reason) for x in r.trace],[(0,5,'a|b'),(5,6,'c')])

    def test_invalid_region(self):
        cfg=GuardConfig(region_finders=(lambda t,l:(ProtectedRegion(0,99,'a'),),))
        with self.assertRaises(ValueError): self.n(guards=cfg).normalize('5')

    def test_same_span_valid_alternative(self):
        bad=rule('CARDINAL.invalid','42','',500,True)
        registry=DEFAULT_REGISTRY.with_rule(bad)
        for strategy in ('greedy_priority','longest_match','specificity','weighted_interval'):
            r=self.n(registry,False,strategy=strategy).inspect_candidates('42')
            self.assertEqual(r.result.text,'сорок два')
            self.assertEqual(r.decisions[0].reason,'semantic_invalid:probe_rejected')
            self.assertEqual(r.result.trace[0].rule_id,'CARDINAL.basic')

    def test_invalid_no_same_span_does_not_fall_back_by_default_priority(self):
        bad=rule('CARDINAL.invalid',r'42 43','',500,True)
        registry=DEFAULT_REGISTRY.with_rule(bad)
        r=self.n(registry,False).inspect_candidates('42 43')
        self.assertEqual(r.result.text,'42 43')
        self.assertEqual(r.result.trace[0].reason,'probe_rejected')

    def test_parse_cached(self):
        calls=[]
        spec=rule('CARDINAL.probe','42','answer')
        old=spec.parse
        def parse(*args):
            calls.append(1); return old(*args)
        r=self.n(RuleRegistry((replace(spec,parse=parse),)),False).normalize('42')
        self.assertEqual(r.text,'answer'); self.assertEqual(len(calls),1)

    def test_custom_context_guard(self):
        seen=[]
        def guard(view,spec):
            seen.append((view.original,view.left,view.right,view.locale_id))
            if view.left.endswith('abc ') and spec.id=='CARDINAL.basic': return 'probe_context_veto'
        cfg=GuardConfig(candidate_guards=(guard,))
        r=self.n(guards=cfg).inspect_candidates('abc 42')
        self.assertEqual(r.result.text,'abc 42')
        self.assertEqual(r.decisions[0].reason,'probe_context_veto')
        self.assertEqual(seen,[('42','abc ','','uk-UA')])

    def test_explicit_disable_prevalidation(self):
        reg=DEFAULT_REGISTRY.with_rule(rule('CARDINAL.invalid','42','',500,True))
        r=self.n(reg,False,GuardConfig(prevalidate=False)).normalize('42')
        self.assertEqual(r.text,'42'); self.assertEqual(r.trace[0].reason,'probe_rejected')

    def test_region_finders_disable(self):
        r=self.n(protect=False,guards=GuardConfig(region_finders=())).normalize('1/abc')
        self.assertEqual(r.text,'один/abc')

    def test_determinism_and_inventory(self):
        text='Маса 1,50 кг; 1/abc; 42.'
        n=self.n(); a=n.inspect_candidates(text); b=n.inspect_candidates(text)
        self.assertEqual(a,b)
        old=self.n(guards=None).inspect_candidates(text)
        key=lambda r:[(d.index,d.start,d.end,d.rule_id) for d in r.decisions]
        self.assertEqual(key(a),key(old))
        cursor=0; out=[]
        for t in a.result.trace:
            self.assertGreaterEqual(t.start,cursor)
            self.assertEqual(text[t.start:t.end],t.original)
            out.extend((text[cursor:t.start],t.replacement)); cursor=t.end
        self.assertEqual(''.join(out)+text[cursor:],a.result.text)

    def test_no_automatic_cross_class_fallback(self):
        bad=rule('DATE.invalid','42','',500,True)
        r=self.n(DEFAULT_REGISTRY.with_rule(bad),False).inspect_candidates('42')
        self.assertEqual(r.result.text,'42')
        self.assertEqual(r.result.trace[0].rule_id,'DATE.invalid')
        self.assertEqual(r.result.trace[0].reason,'probe_rejected')

    def test_context_guard_trace_reason(self):
        cfg=GuardConfig(candidate_guards=(lambda view,spec: 'context_veto',))
        r=self.n(guards=cfg).normalize('42')
        self.assertEqual(r.trace[0].reason,'context_veto')
