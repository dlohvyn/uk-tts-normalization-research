"""Engineering controls, not independently annotated gold examples."""
import unittest
from dataclasses import dataclass
from rule_based import Normalizer, RuleSpec, RuleRegistry, RuleConfigurationError, ExecutionStrategy
from rule_based.rules import DEFAULT_REGISTRY, cardinal, decimal, measure

REVERSED = RuleRegistry(tuple(reversed(DEFAULT_REGISTRY.rules)))


@dataclass(frozen=True)
class ProbeValue:
    raw: str

    def attributes(self):
        return {'probe': self.raw}


def probe(id, pattern, output, priority=400, reject=False):
    def parse(match, locale, units):
        if reject:
            raise ValueError('probe_rejected')
        return ProbeValue(match[0])
    return RuleSpec(id, id.split('.')[0], priority, lambda l, u: pattern,
                    parse, lambda v: output)


class ExecutionTests(unittest.TestCase):
    def test_default_legacy(self):
        self.assertEqual(Normalizer().strategy, ExecutionStrategy.SCANNER_FIRST)
        self.assertEqual(Normalizer().normalize('5 кг'), Normalizer(strategy='scanner_first').normalize('5 кг'))

    def test_order_is_only_difference_in_direct_passes(self):
        seq = Normalizer(registry=REVERSED, strategy='sequential', protect_envelopes=False)
        pri = Normalizer(registry=REVERSED, strategy='priority', protect_envelopes=False)
        self.assertEqual(seq.normalize('5 кг').text, 'п’ять кг')
        self.assertEqual(pri.normalize('5 кг').text, 'п’ять кілограмів')
        self.assertEqual(seq.normalize('1,50 кг').text, 'один,п’ятдесят кг')

    def test_same_order_same_result(self):
        for guard in (False, True):
            a = Normalizer(strategy='sequential', protect_envelopes=guard)
            b = Normalizer(strategy='priority', protect_envelopes=guard)
            for raw in ('5 кг', '1,50 кг', '31.02.2026', '5–7 кг', '12/05', 'A123'):
                self.assertEqual(a.normalize(raw), b.normalize(raw))

    def test_protection_whole_envelope(self):
        for strategy in ('sequential', 'priority'):
            n = Normalizer(registry=REVERSED, strategy=strategy)
            for raw in ('31.02.2026', '5–7 кг', '5 м²', '12/05', '1 м 25 см', 'USD 150'):
                with self.subTest(raw=raw, strategy=strategy):
                    r = n.normalize(raw)
                    self.assertEqual(r.text, raw)
                    self.assertEqual([(t.original, t.status) for t in r.trace], [(raw, 'unresolved')])
            self.assertEqual(n.normalize('1,50 кг').text, 'одна ціла п’ятдесят сотих кілограма')

    def test_priority_not_sufficient(self):
        n = Normalizer(strategy='priority', protect_envelopes=False)
        self.assertNotEqual(n.normalize('31.02.2026').text, '31.02.2026')
        self.assertNotEqual(n.normalize('5–7 кг').text, '5–7 кг')

    def test_alphabetic_rule_not_dependent_on_scanner(self):
        rule = probe('ABBREVIATION.probe', r'обл\.', 'область')
        registry = DEFAULT_REGISTRY.with_rule(rule)
        self.assertEqual(Normalizer(registry=registry).normalize('обл.').trace, ())
        for strategy in ('sequential', 'priority'):
            r = Normalizer(strategy=strategy, registry=registry).normalize('Дніпропетровська обл. 5 кг')
            self.assertEqual(r.text, 'Дніпропетровська область п’ять кілограмів')
            self.assertEqual(r.trace[0].rule_id, rule.id)

    def test_generated_output_not_rewritten(self):
        a = probe('ABBREVIATION.probe', 'abc', '42', priority=400)
        n = Normalizer(strategy='priority', registry=DEFAULT_REGISTRY.with_rule(a))
        r = n.normalize('abc 5')
        self.assertEqual(r.text, '42 п’ять')
        self.assertEqual([t.original for t in r.trace], ['abc', '5'])

    def test_rejected_match_locked(self):
        a = probe('CARDINAL.rejected', '42', '', reject=True)
        r = Normalizer(strategy='priority', registry=DEFAULT_REGISTRY.with_rule(a)).normalize('42')
        self.assertEqual(r.text, '42')
        self.assertEqual((r.trace[0].rule_id, r.trace[0].reason), (a.id, 'probe_rejected'))

    def test_original_offsets_and_reconstruction(self):
        n = Normalizer(strategy='priority', registry=REVERSED)
        s = '🙂 5 кг; 7 м; 31.02.2026; 1,50.'
        r = n.normalize(s)
        self.assertEqual(r.trace[0].start, 2)
        cursor = 0
        parts = []
        for t in r.trace:
            self.assertGreaterEqual(t.start, cursor)
            self.assertEqual(s[t.start:t.end], t.original)
            parts += [s[cursor:t.start], t.replacement]
            cursor = t.end
        self.assertEqual(''.join(parts) + s[cursor:], r.text)

    def test_zero_width_runtime_error(self):
        a = probe('ABBREVIATION.zero', r'(?=abc)', 'x')
        with self.assertRaisesRegex(RuleConfigurationError, 'zero-width'):
            Normalizer(strategy='priority', registry=RuleRegistry((a,))).normalize('abc')

    def test_priority_tie_is_declaration_order(self):
        a = probe('ABBREVIATION.a', 'abc', 'first')
        b = probe('ABBREVIATION.b', 'abc', 'second')
        for rules, expected in (((a,b), 'first'), ((b,a), 'second')):
            self.assertEqual(Normalizer(strategy='priority', registry=RuleRegistry(rules)).normalize('abc').text, expected)

    def test_guard_ambiguity(self):
        n = Normalizer('en-US', strategy='priority')
        r = n.normalize('5m')
        self.assertEqual(r.text, '5m')
        self.assertEqual(r.trace[0].reason, 'ambiguous_scale_or_unit')

    def test_invalid_configuration(self):
        with self.assertRaises(ValueError):
            Normalizer(strategy='bad')
        with self.assertRaises(ValueError):
            Normalizer(protect_envelopes=False)
        with self.assertRaises(TypeError):
            Normalizer(strategy='priority', protect_envelopes=1)

    def test_empty_registry_with_guard(self):
        r = Normalizer(strategy='sequential', registry=RuleRegistry()).normalize('5 кг')
        self.assertEqual(r.text, '5 кг')
        self.assertEqual(r.trace[0].reason, 'unsupported_shape')

    def test_deleted_source_does_not_create_cross_source_match(self):
        a = probe('SYMBOL.delete', '!', '', priority=500)
        b = probe('SYMBOL.joined', r'\?\?', 'joined', priority=400)
        r = Normalizer(strategy='priority', registry=RuleRegistry((a,b)), protect_envelopes=False).normalize('?!?')
        self.assertEqual(r.text, '??')
        self.assertEqual([t.rule_id for t in r.trace], [a.id])
