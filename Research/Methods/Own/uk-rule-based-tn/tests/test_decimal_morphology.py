"""Candidate references and structural checks; not independently annotated gold."""
from decimal import Decimal
import unittest
from rule_based import Normalizer
from rule_based.locales import LOCALES
from rule_based.parsing.numeric import NumericValue, parse_number
from rule_based.verbalization.decimal import verbalize_decimal, DecimalMode, PrecisionPolicy
from rule_based.verbalization.morphology import Case
from rule_based.verbalization.fraction_agreement import denominator_form


def v(raw, locale='uk-UA', **kwargs):
    return verbalize_decimal(parse_number(raw, LOCALES[locale]), **kwargs)


class DecimalMorphologyTests(unittest.TestCase):
    def test_methodology_direct_references(self):
        refs = {'1,1':'одна ціла одна десята', '21,21':'двадцять одна ціла двадцять одна сота',
                '5,01':'п’ять цілих одна сота', '0,05':'нуль цілих п’ять сотих',
                '0,005':'нуль цілих п’ять тисячних', '1,50':'одна ціла п’ятдесят сотих',
                '1,500':'одна ціла п’ятсот тисячних', '5,00':'п’ять цілих нуль сотих',
                '−12,5':'мінус дванадцять цілих п’ять десятих', '0,00':'нуль цілих нуль сотих'}
        for raw, expected in refs.items():
            with self.subTest(raw=raw): self.assertEqual(v(raw), expected)

    def test_six_cases_plural(self):
        refs = ('дві цілих п’ять десятих','двох цілих п’яти десятих','двом цілим п’ятьом десятим',
                'дві цілих п’ять десятих','двома цілими п’ятьма десятими','двох цілих п’яти десятих')
        for case, expected in zip(Case, refs):
            with self.subTest(case=case): self.assertEqual(v('2,5',case=case), expected)

    def test_six_cases_singular(self):
        refs=('одна ціла одна десята','однієї цілої однієї десятої','одній цілій одній десятій',
              'одну цілу одну десяту','однією цілою однією десятою','одній цілій одній десятій')
        for case, expected in zip(Case,refs):
            with self.subTest(case=case): self.assertEqual(v('1,1',case=case),expected)

    def test_mixed_agreement_and_teens(self):
        self.assertEqual(v('11,11'), 'одинадцять цілих одинадцять сотих')
        self.assertEqual(v('5,01',case='instrumental'), 'п’ятьма цілими однією сотою')
        self.assertEqual(v('21,21',case='genitive'), 'двадцяти однієї цілої двадцяти однієї сотої')
        self.assertEqual(v('21,12',case='accusative'), 'двадцять одну цілу дванадцять сотих')

    def test_nominal_government_candidates(self):
        # Engineering candidates, independently review before promotion to gold.
        self.assertEqual(v('0,00',case='instrumental'), 'нулем цілих нулем сотих')
        self.assertEqual(v('0,1000',case='dative'), 'нулю цілих одній тисячі десятитисячних')
        self.assertEqual(v('1000,1',case='instrumental'), 'однією тисячею цілих однією десятою')

    def test_precision_variants_distinct(self):
        refs=('одна ціла п’ять десятих','одна ціла п’ятдесят сотих','одна ціла п’ятсот тисячних','одна ціла п’ять тисяч десятитисячних')
        for i,expected in enumerate(refs): self.assertEqual(v('1,5'+'0'*i),expected)
        self.assertEqual(v('1,0750'),'одна ціла сімсот п’ятдесят десятитисячних')
        self.assertEqual(len(set(refs)),4)

    def test_locale_not_verbalization_language(self):
        inputs=[('1\u00a0250,75','uk-UA'),('1,250.75','en-US'),('1,250.75','en-GB')]
        for raw,loc in inputs:
            self.assertEqual(v(raw,loc),'одна тисяча двісті п’ятдесят цілих сімдесят п’ять сотих')

    def test_sign_and_negative_zero(self):
        for sign,word in [('+','плюс '),('-','мінус '),('−','мінус ')]:
            self.assertEqual(v(sign+'0,00'),word+'нуль цілих нуль сотих')
            self.assertEqual(v(sign+'0,05',mode='SEPARATOR_BASED'),word+'нуль кома нуль п’ять')

    def test_conjunction(self):
        self.assertEqual(v('2,5',conjunction=True,case='genitive'), 'двох цілих і п’яти десятих')

    def test_separator_preserves_each_digit(self):
        self.assertEqual(v('1,0750',mode='SEPARATOR_BASED'),'один кома нуль сім п’ять нуль')
        self.assertEqual(v('0.05','en-US',mode='SEPARATOR_BASED'),'нуль кома нуль п’ять')
        self.assertEqual(v('2,1',mode=DecimalMode.SEPARATOR_BASED),'два кома один')

    def test_simplify_explicit_only(self):
        self.assertEqual(v('1,50',policy='SIMPLIFY_VALUE'),'одна ціла п’ять десятих')
        self.assertEqual(v('5,00',policy='SIMPLIFY_VALUE'),'п’ять')
        self.assertEqual(v('−0,00',policy='SIMPLIFY_VALUE'),'мінус нуль')
        self.assertEqual(v('1,00',policy='SIMPLIFY_VALUE',gender='f',case='genitive'),'однієї')
        value=parse_number('5,00',LOCALES['uk-UA']); verbalize_decimal(value,policy='SIMPLIFY_VALUE')
        self.assertEqual(value.number_type,'DECIMAL'); self.assertEqual(value.scale,2)
        self.assertEqual(value.exact,Decimal('5.00'))

    def test_natural_explicit_gender_and_policy(self):
        for case in Case:
            for gender,word in [('m','півтора'),('n','півтора'),('f','півтори')]:
                self.assertEqual(v('1,50',mode='NATURAL',policy=PrecisionPolicy.SIMPLIFY_VALUE,gender=gender,case=case),word)

    def test_reject_unsupported_modes_and_grammar(self):
        checks=[('1,5',dict(mode='NATURAL',gender='f'),'natural_requires_simplify_value'),
                ('1,5',dict(mode='NATURAL',policy='SIMPLIFY_VALUE'),'unresolved_gender'),
                ('2,25',dict(mode='NATURAL',policy='SIMPLIFY_VALUE',gender='m'),'unsupported_natural_reading'),
                ('1,5',dict(mode='SEPARATOR_BASED',case='genitive'),'unsupported_separator_case'),
                ('1,5',dict(mode='SEPARATOR_BASED',policy='SIMPLIFY_VALUE'),'unsupported_separator_policy'),
                ('1,5',dict(mode='SEPARATOR_BASED',conjunction=True),'invalid_conjunction_option'),
                ('1,5',dict(case='vocative'),'unknown_or_unsupported_case'),
                ('1,00',dict(policy='SIMPLIFY_VALUE'),'unresolved_gender')]
        for raw,kwargs,msg in checks:
            with self.subTest(raw=raw,kwargs=kwargs), self.assertRaisesRegex(ValueError,msg): v(raw,**kwargs)
        with self.assertRaises(ValueError): v('1,5',mode='EXPAND_VALUE')
        with self.assertRaises(ValueError): v('1,5',policy='FRACTIONAL')

    def test_reject_invalid_direct_numeric_values(self):
        for value,msg in [(NumericValue(1),'expected_decimal_value'),(NumericValue(1,fractional_digits=''),'invalid_fractional_digits'),(NumericValue(1,fractional_digits='²'),'invalid_fractional_digits'),(NumericValue(1,fractional_digits='12345'),'precision_out_of_scope'),(NumericValue(-1,fractional_digits='5'),'integer_out_of_scope'),(NumericValue(1,'±','5'),'invalid_numeric_sign')]:
            with self.subTest(value=value),self.assertRaisesRegex(ValueError,msg): verbalize_decimal(value)

    def test_shared_denominator_soft_and_compound(self):
        self.assertEqual(denominator_form(1,3,'nominative'),'третя')
        self.assertEqual(denominator_form(2,3,'dative'),'третім')
        self.assertEqual(denominator_form(1,21,'accusative'),'двадцять першу')
        with self.assertRaisesRegex(ValueError,'denominator_out_of_scope'): denominator_form(1,0,'nominative')

    def test_engine_integration_default_only(self):
        result=Normalizer().normalize('Маса — 1,50 кг; частка — 0,005.')
        self.assertEqual(result.text,'Маса — одна ціла п’ятдесят сотих кілограма; частка — нуль цілих п’ять тисячних.')
        self.assertEqual([x.attributes['scale'] for x in result.trace],[2,3])
        for raw in ('1,5 млн','1,5–2,5','1–2,5 млн','12,50 грн'):
            with self.subTest(raw=raw):
                result=Normalizer().normalize(raw)
                self.assertEqual(result.text,raw)
                self.assertTrue(all(x.status=='unresolved' for x in result.trace))

    def test_exhaustive_fractional_place_structure(self):
        # All 1..4 digit strings incl. zeros x 6 cases. Independent table of
        # denominator endings, not a gold assertion for every whole output.
        stems=('десят','сот','тисячн','десятитисячн')
        singular=('а','ої','ій','у','ою','ій')
        plural=('их','их','им','их','ими','их')
        count=0
        for width,stem in enumerate(stems,1):
            for n in range(10**width):
                digits=f'{n:0{width}d}'; value=NumericValue(2,fractional_digits=digits)
                for idx,case in enumerate(Case):
                    result=verbalize_decimal(value,case=case)
                    ending=(singular[idx] if n%10==1 and n%100!=11 else 'их' if n%1000==0 else plural[idx])
                    self.assertTrue(result.endswith(' '+stem+ending),(digits,case,result))
                    self.assertFalse(any(c.isdigit() for c in result))
                    count+=1
                self.assertEqual(value.scale,width)
            # Every string length preserved separately, not via float conversion.
        self.assertEqual(count,66660)
