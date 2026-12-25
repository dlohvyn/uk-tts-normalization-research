import unittest
from dataclasses import replace, FrozenInstanceError
from rule_based import Normalizer, RuleSpec, RuleRegistry, RuleConfigurationError
from rule_based.rules import DEFAULT_REGISTRY
from rule_based.rules import cardinal, decimal, measure
from rule_based.locales import LOCALES
from rule_based.resources import load_units


class RuleRegistryTests(unittest.TestCase):
    def test_default_order(self):
        self.assertEqual([r.id for r in DEFAULT_REGISTRY.ordered()],
                         [measure.ID, decimal.ID, cardinal.ID])

    def test_priority_not_declaration_order(self):
        r = RuleRegistry((cardinal.RULE, measure.RULE, decimal.RULE))
        self.assertEqual(r.ordered(), DEFAULT_REGISTRY.ordered())

    def test_equal_priority_stable(self):
        a = replace(cardinal.RULE, priority=100)
        b = replace(decimal.RULE, priority=100)
        self.assertEqual(RuleRegistry((b, a)).ordered(), (b, a))

    def test_duplicate_id(self):
        with self.assertRaisesRegex(RuleConfigurationError, 'duplicate rule id'):
            DEFAULT_REGISTRY.with_rule(cardinal.RULE)

    def test_immutable_snapshot(self):
        raw = [cardinal.RULE]
        r = RuleRegistry(raw)
        raw.append(decimal.RULE)
        self.assertEqual(r.rules, (cardinal.RULE,))
        with self.assertRaises(FrozenInstanceError):
            r.rules = ()
        with self.assertRaises(FrozenInstanceError):
            cardinal.RULE.priority = 0

    def test_invalid_metadata(self):
        for kwargs in [{'id': 'foo'}, {'semiotic_class': 'RANGE'},
                       {'priority': True}, {'priority': 1.5}, {'render': None}]:
            with self.subTest(kwargs=kwargs), self.assertRaises((ValueError, TypeError)):
                replace(cardinal.RULE, **kwargs)

    def test_invalid_regex_rejected_early(self):
        for builder in [lambda l,u: '[', lambda l,u: 'a*', lambda l,u: 3]:
            rule = replace(cardinal.RULE, pattern=builder)
            with self.subTest(builder=builder), self.assertRaisesRegex(RuleConfigurationError, cardinal.ID):
                Normalizer(registry=RuleRegistry((rule,)))

    def test_compile_per_locale(self):
        units = load_units()
        uk = DEFAULT_REGISTRY.compile(LOCALES['uk-UA'], units)
        us = DEFAULT_REGISTRY.compile(LOCALES['en-US'], units)
        self.assertIsNotNone(uk[1].regex.fullmatch('1,50'))
        self.assertIsNone(us[1].regex.fullmatch('1,50'))
        self.assertIsNotNone(us[1].regex.fullmatch('1.50'))

    def test_disable_rule_preserves_unresolved(self):
        r = Normalizer(registry=DEFAULT_REGISTRY.without(measure.ID)).normalize('5 кг')
        self.assertEqual(r.text, '5 кг')
        self.assertEqual(r.trace[0].status, 'unresolved')
        self.assertIsNone(r.trace[0].rule_id)
        with self.assertRaises(KeyError):
            DEFAULT_REGISTRY.without('MONEY.missing')

    def test_empty_registry_not_default(self):
        r = Normalizer(registry=RuleRegistry()).normalize('5')
        self.assertEqual(r.text, '5')
        self.assertEqual(r.trace[0].status, 'unresolved')

    def test_add_isolated_rule_and_priority(self):
        # Synthetic test-only override, NOT a new linguistic rule.
        probe = replace(cardinal.RULE, id='CARDINAL.probe', priority=101,
                        pattern=lambda l,u: '42', render=lambda v: 'test override')
        registry = DEFAULT_REGISTRY.with_rule(probe)
        n = Normalizer(registry=registry)
        self.assertEqual(n.normalize('42').text, 'test override')
        self.assertEqual(n.normalize('42').trace[0].rule_id, probe.id)
        self.assertEqual(n.normalize('5 кг').text, 'п’ять кілограмів')
        self.assertEqual(Normalizer().normalize('42').text, 'сорок два')
        lower = DEFAULT_REGISTRY.with_rule(replace(probe, priority=99))
        self.assertEqual(Normalizer(registry=lower).normalize('42').text, 'сорок два')

    def test_recognized_invalid_does_not_fall_through(self):
        def reject(match, locale, units):
            raise ValueError('test_rejected')
        probe = replace(cardinal.RULE, id='CARDINAL.probe', priority=101,
                        pattern=lambda l,u: '42', parse=reject)
        result = Normalizer(registry=DEFAULT_REGISTRY.with_rule(probe)).normalize('42')
        self.assertEqual(result.text, '42')
        self.assertEqual(result.trace[0].reason, 'test_rejected')
        self.assertEqual(result.trace[0].rule_id, probe.id)

    def test_compile_once_per_normalizer(self):
        calls = []
        def builder(l,u):
            calls.append(l)
            return cardinal.pattern(l,u)
        spec = replace(cardinal.RULE, pattern=builder)
        n = Normalizer(registry=RuleRegistry((spec,)))
        n.normalize('5'); n.normalize('7')
        self.assertEqual(len(calls), 1)

    def test_registry_not_a_scanner_extension(self):
        # An arbitrary alphabetic rule is not discovered by the numeric envelope.
        probe = RuleSpec('ABBREVIATION.probe', 'ABBREVIATION', 400,
                         lambda l,u: 'обл', cardinal.parse, cardinal.render)
        r = Normalizer(registry=DEFAULT_REGISTRY.with_rule(probe)).normalize('обл')
        self.assertEqual(r.text, 'обл')
        self.assertEqual(r.trace, ())
