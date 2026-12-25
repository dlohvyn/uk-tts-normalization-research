import unittest
from dataclasses import dataclass, asdict
from rule_based import Normalizer, GuardConfig, DisambiguationConfig, Cue, SelectionConfig, RuleSpec
from rule_based.rules import DEFAULT_REGISTRY
from rule_based.context import ContextView
from rule_based.execution.selection_strategies import SelectionStrategy


def norm(locale='uk-UA', protect=True, selector='greedy_priority', **kwargs):
    return Normalizer(locale=locale,strategy='candidate',guards=GuardConfig(),protect_envelopes=protect,
                      selection=SelectionConfig(selector),disambiguation=DisambiguationConfig(),**kwargs)


class ContextDisambiguationTests(unittest.TestCase):
    def decision(self,text,locale='uk-UA'):
        r=norm(locale).inspect_candidates(text)
        self.assertEqual(len(r.classifications),1)
        return r.classifications[0],r.result

    def test_same_digits_distinct_roles(self):
        for text,expected in [('Придбали 125 книг','CARDINAL'),('Прочитайте цифри 125','DIGIT'),('PIN-код 125','IDENTIFIER'),('Телефон 125','TELEPHONE')]:
            with self.subTest(text=text): self.assertEqual(self.decision(text)[0].selected_class,expected)

    def test_leading_zeros_not_digit_evidence(self):
        self.assertIsNone(self.decision('007')[0].selected_class)
        c,r=self.decision('Кількість: 007'); self.assertEqual(c.selected_class,'CARDINAL');self.assertEqual(r.trace[0].status,'unresolved')
        self.assertEqual(self.decision('Прочитайте цифри 007')[0].selected_class,'DIGIT')

    def test_grouping_not_digit_evidence(self):
        self.assertIsNone(self.decision('1 250')[0].selected_class)
        self.assertEqual(self.decision('Кількість: 1 250')[0].selected_class,'CARDINAL')
        self.assertEqual(self.decision('Прочитайте цифри 1 250')[0].selected_class,'DIGIT')

    def test_date_decimal_same_format(self):
        c,r=self.decision('Дата 12.05','en-US');self.assertEqual(c.selected_class,'DATE');self.assertEqual(r.text,'Дата 12.05')
        c,r=self.decision('Значення параметра — 12.05','en-US');self.assertEqual(c.selected_class,'DECIMAL');self.assertEqual(r.text,'Значення параметра — дванадцять цілих п’ять сотих')

    def test_locale_mismatch_abstains(self):
        c,r=self.decision('Значення параметра — 12.05');self.assertIsNone(c.selected_class);self.assertEqual(r.text,'Значення параметра — 12.05')

    def test_same_slash_date_fraction(self):
        self.assertEqual(self.decision('Дата 3/4')[0].selected_class,'DATE')
        self.assertEqual(self.decision('Використали 3/4 матеріалу')[0].selected_class,'FRACTION')
        self.assertIsNone(self.decision('3/4')[0].selected_class)
        self.assertEqual(self.decision('3⁄4')[0].selected_class,'FRACTION')

    def test_time_duration_and_abstention(self):
        self.assertEqual(self.decision('Зустріч о 2:30')[0].selected_class,'TIME')
        self.assertEqual(self.decision('Тривалість — 2:30')[0].selected_class,'DURATION')
        self.assertIsNone(self.decision('2:30')[0].selected_class)

    def test_day_period_span(self):
        c,r=self.decision('Початок 2:30 p.m.');self.assertEqual((c.original,c.selected_class),('2:30 p.m.','TIME'));self.assertEqual(r.trace[0].original,c.original)

    def test_full_date_shape_not_validation(self):
        c,r=self.decision('Дата 31.02.2026');self.assertEqual(c.selected_class,'DATE');self.assertEqual(r.trace[0].status,'unresolved')
        self.assertIsNone(self.decision('31.02.2026')[0].selected_class)

    def test_conflicting_lexical_evidence(self):
        c,r=self.decision('Прочитайте цифри 125 книг');self.assertIsNone(c.selected_class);self.assertEqual(c.reason,'conflicting_lexical_evidence');self.assertEqual(r.text,'Прочитайте цифри 125 книг')

    def test_evidence_aggregation(self):
        c,_=self.decision('Використали 3/4 матеріалу');self.assertEqual(dict(c.scores)['FRACTION'],6);self.assertEqual({e.id for e in c.evidence},{'fraction_label','fraction_noun'})

    def test_thresholds_configurable(self):
        view=ContextView('125',0,3,'uk-UA');self.assertIsNone(DisambiguationConfig().classify(view).selected_class)
        self.assertEqual(DisambiguationConfig(minimum_score=1,minimum_margin=1).classify(view).selected_class,'CARDINAL')

    def test_custom_cue(self):
        cfg=DisambiguationConfig(cues=(Cue('local','DIGIT','left',('диктуйте',)),))
        text='Диктуйте 123';view=ContextView(text,9,len(text),'uk-UA');self.assertEqual(cfg.classify(view).selected_class,'DIGIT')

    def test_cue_validation(self):
        for args in [('x','BAD','left',('abc',)),('x','DIGIT','bad',('abc',)),('x','DIGIT','left',())]:
            with self.assertRaises(ValueError): Cue(*args)
        with self.assertRaises(ValueError): DisambiguationConfig(minimum_margin=0)

    def test_bounded_context_no_cross_clause(self):
        c,_=self.decision('Код; 125');self.assertIsNone(c.selected_class)
        c,_=self.decision('Код\n125');self.assertIsNone(c.selected_class)
        text='Код 125';c=DisambiguationConfig(window=0).classify(ContextView(text,4,7,'uk-UA',0));self.assertIsNone(c.selected_class)

    def test_full_span_and_other_entities(self):
        t='Код 125; маса 5 кг.';r=norm().inspect_candidates(t);self.assertEqual(r.result.text,'Код 125; маса п’ять кілограмів.');self.assertEqual(r.classifications[0].original,'125');self.assertEqual([x.status for x in r.result.trace],['unresolved','resolved'])

    def test_all_selectors_preserve_unsupported_class(self):
        for loc in ('uk-UA','en-GB','en-US'):
            for selector in SelectionStrategy:
                for protect in (True,False):
                    with self.subTest(loc=loc,selector=selector,protect=protect):
                        r=norm(loc,protect,selector).inspect_candidates('Прочитайте цифри 0 0 7');self.assertEqual(r.result.text,'Прочитайте цифри 0 0 7');self.assertEqual(len(r.result.trace),1);self.assertEqual(r.result.trace[0].original,'0 0 7')

    def test_exact_span_registered_alternative(self):
        @dataclass(frozen=True)
        class Probe:
            raw: str
            def attributes(self): return {'raw':self.raw}
        rule=RuleSpec('DIGIT.probe','DIGIT',1,lambda l,u:r'[0-9]+',lambda m,l,u:Probe(m[0]),lambda p:' '.join({'1':'один','2':'два','5':'п’ять'}[x] for x in p.raw))
        registry=DEFAULT_REGISTRY.with_rule(rule)
        r=norm(registry=registry).inspect_candidates('Прочитайте цифри 125')
        self.assertEqual(r.result.text,'Прочитайте цифри один два п’ять')
        self.assertTrue(any(d.reason=='classification:class_mismatch:DIGIT' for d in r.decisions))

    def test_opt_in_only(self):
        n=Normalizer(strategy='candidate',guards=GuardConfig());r=n.inspect_candidates('125');self.assertFalse(hasattr(r,'classifications'));self.assertEqual(r.result.text,'сто двадцять п’ять')
        with self.assertRaises(ValueError): Normalizer(disambiguation=DisambiguationConfig())

    def test_malformed_slash_preserved(self):
        r=norm().inspect_candidates('1/abc');self.assertEqual(r.result.text,'1/abc');self.assertEqual(r.classifications,());self.assertEqual(r.result.trace[0].reason,'unsupported_slash_tail')

    def test_positive_phone_label(self):
        c,r=self.decision('Телефон +380');self.assertEqual(c.selected_class,'TELEPHONE');self.assertEqual(r.text,'Телефон +380')

    def test_report_coordinates(self):
        t='📘 Код 125; маса 5 кг.';r=norm().inspect_candidates(t);c=r.classifications[0];self.assertEqual(t[c.start:c.end],c.original)
