"""Candidate discovery, deterministic selection and original-source semantics."""
import unittest
from dataclasses import dataclass
from rule_based import Normalizer, RuleRegistry, RuleSpec, RuleConfigurationError
from rule_based.rules import DEFAULT_REGISTRY

@dataclass(frozen=True)
class Probe:
    raw: str
    def attributes(self): return {'probe': self.raw}

def rule(id, pattern, replacement, priority=400, reject=False):
    def parse(m, l, u):
        if reject: raise ValueError('probe_rejected')
        return Probe(m[0])
    return RuleSpec(id,id.split('.')[0],priority,lambda l,u:pattern,parse,lambda v:replacement)

class CandidateTests(unittest.TestCase):
    def n(self, rules=None, protect=True, locale='uk-UA'):
        return Normalizer(locale,registry=rules,strategy='candidate',protect_envelopes=protect)

    def test_original_candidates(self):
        r=self.n(protect=False).inspect_candidates('1,50 кг')
        self.assertEqual([(d.original,d.disposition,d.reason) for d in r.decisions],
                         [('1,50 кг','selected',None),('1,50','rejected','overlap'),('1','rejected','overlap'),('50','rejected','overlap')])
        self.assertEqual([d.conflicts_with for d in r.decisions[1:]],[0,0,0])
        self.assertEqual(r.result.text,'одна ціла п’ятдесят сотих кілограма')

    def test_protected_cases(self):
        for raw in ('31.02.2026','5–7 кг','5 м²','12/05','1 м 25 см','USD 150'):
            r=self.n().inspect_candidates(raw)
            self.assertEqual(r.result.text,raw)
            self.assertEqual([(t.original,t.status) for t in r.result.trace],[(raw,'unresolved')])
            self.assertTrue(all(d.disposition=='rejected' for d in r.decisions))

    def test_discovery_independent_of_envelopes(self):
        a=self.n(protect=False).inspect_candidates('1,50 кг')
        b=self.n().inspect_candidates('1,50 кг')
        self.assertEqual([(d.index,d.start,d.end,d.rule_id) for d in a.decisions],[(d.index,d.start,d.end,d.rule_id) for d in b.decisions])
        self.assertEqual(b.decisions[1].reason,'protected_envelope')

    def test_non_numeric_extension(self):
        p=rule('ABBREVIATION.probe',r'обл\.','область')
        self.assertEqual(self.n(DEFAULT_REGISTRY.with_rule(p)).normalize('обл. 5 кг').text,'область п’ять кілограмів')

    def test_original_context_not_live_context(self):
        a=rule('ABBREVIATION.first','abc','xyz',500)
        b=rule('ABBREVIATION.context',r'(?<=abc )def','done',400)
        registry=RuleRegistry((a,b))
        self.assertEqual(self.n(registry,False).normalize('abc def').text,'xyz done')
        self.assertEqual(Normalizer(registry=registry,strategy='priority',protect_envelopes=False).normalize('abc def').text,'xyz def')

    def test_generated_text_not_candidate(self):
        a=rule('ABBREVIATION.first','abc','42',500)
        r=self.n(DEFAULT_REGISTRY.with_rule(a),False).inspect_candidates('abc 5')
        self.assertEqual(r.result.text,'42 п’ять')
        self.assertNotIn('42',[d.original for d in r.decisions])

    def test_rejected_selected_candidate_no_fallback(self):
        a=rule('CARDINAL.invalid','42','',500,True)
        r=self.n(DEFAULT_REGISTRY.with_rule(a),False).inspect_candidates('42')
        self.assertEqual(r.result.text,'42')
        self.assertEqual(r.result.trace[0].reason,'probe_rejected')
        self.assertEqual(r.decisions[0].disposition,'selected')
        self.assertEqual(r.decisions[1].reason,'overlap')

    def test_same_span_tie(self):
        a=rule('ABBREVIATION.first','abc','first')
        b=rule('ABBREVIATION.second','abc','second')
        for rules,expected in (((a,b),'first'),((b,a),'second')):
            self.assertEqual(self.n(RuleRegistry(rules),False).normalize('abc').text,expected)

    def test_partial_crossing_and_adjacent(self):
        a=rule('SYMBOL.a',r'!\?', 'A',500)
        b=rule('SYMBOL.b',r'\?\+', 'B',400)
        c=rule('SYMBOL.c',r'\+', 'C',300)
        r=self.n(RuleRegistry((a,b,c)),False).inspect_candidates('!?+')
        self.assertEqual(r.result.text,'AC')
        self.assertEqual(r.decisions[1].reason,'overlap')
        self.assertEqual(r.decisions[1].conflicts_with,0)
        self.assertEqual([(t.start,t.end) for t in r.result.trace],[(0,2),(2,3)])

    def test_boundary_rejection(self):
        r=self.n(protect=False).inspect_candidates('A123')
        self.assertEqual(r.result.text,'A123')
        self.assertEqual(r.decisions[0].reason,'word_boundary')

    def test_ambiguous_scale(self):
        r=self.n(locale='en-US').inspect_candidates('5m')
        self.assertEqual(r.result.trace[0].reason,'ambiguous_scale_or_unit')
        self.assertIn('ambiguous_scale_or_unit',[d.reason for d in r.decisions])

    def test_zero_width_configuration(self):
        a=rule('ABBREVIATION.zero',r'(?=abc)','x')
        with self.assertRaisesRegex(RuleConfigurationError,'zero-width'):
            self.n(RuleRegistry((a,))).normalize('abc')

    def test_empty_registry(self):
        r=self.n(RuleRegistry()).inspect_candidates('5 кг')
        self.assertEqual(r.decisions,())
        self.assertEqual(r.result.trace[0].reason,'unsupported_shape')

    def test_no_match_and_mode_validation(self):
        self.assertEqual(self.n().inspect_candidates('Текст').decisions,())
        with self.assertRaises(ValueError): Normalizer().inspect_candidates('5')

    def test_renderer_empty_replacement(self):
        a=rule('SYMBOL.delete','!','')
        r=self.n(RuleRegistry((a,)),False).inspect_candidates('🙂!')
        self.assertEqual(r.result.text,'🙂')
        self.assertEqual((r.result.trace[0].start,r.result.trace[0].end),(1,2))

    def test_deterministic_and_public_api(self):
        n=self.n()
        s='🙂 5 кг; 1,50; 31.02.2026.'
        self.assertEqual(n.inspect_candidates(s),n.inspect_candidates(s))
        self.assertEqual(n.inspect_candidates(s).result,n.normalize(s))
