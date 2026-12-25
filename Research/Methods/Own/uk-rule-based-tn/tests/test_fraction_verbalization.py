"""Candidate fixtures from methodology/FRACTION.md; not independently annotated gold."""
import unittest
from fractions import Fraction
from rule_based import Normalizer
from rule_based.locales import LOCALES
from rule_based.parsing.fraction import FractionValue, parse_fraction, MAX_COMPONENT
from rule_based.parsing.numeric import ParseError
from rule_based.resources import load_fraction_morphology
from rule_based.verbalization.fraction import verbalize_fraction
from rule_based.verbalization.numeric import verbalize
from rule_based.verbalization.morphology import Case


def p(raw, locale='uk-UA'):
    return parse_fraction(raw, LOCALES[locale])


def v(raw, **features):
    return verbalize_fraction(p(raw), **features)


class FractionTests(unittest.TestCase):
    def test_all_19_unicode_chars(self):
        # Explicit oracle inventory from methodology, not from implementation table.
        expected = {'½':(1,2),'⅓':(1,3),'⅔':(2,3),'↉':(0,3),'¼':(1,4),'¾':(3,4),
                    '⅕':(1,5),'⅖':(2,5),'⅗':(3,5),'⅘':(4,5),'⅙':(1,6),'⅚':(5,6),
                    '⅐':(1,7),'⅛':(1,8),'⅜':(3,8),'⅝':(5,8),'⅞':(7,8),'⅑':(1,9),'⅒':(1,10)}
        self.assertEqual(len(load_fraction_morphology()['vulgar_fractions']),19)
        for char,(n,d) in expected.items():
            with self.subTest(char=char):
                x=p(char); self.assertEqual((x.numerator,x.denominator,x.integer_part),(n,d,None))
                self.assertEqual(x.original,char); self.assertEqual(x.notation,'vulgar')
                self.assertIsNone(x.fraction_separator); self.assertEqual(x.exact,Fraction(n,d))
                self.assertEqual(verbalize_fraction(x),v(f'{n}/{d}'))

    def test_mixed_separators_and_boundaries(self):
        for sep in (' ','\u00a0','\u202f','\u2060'):
            for tail in ('1/2','1⁄2','½','¹⁄₂'):
                raw='2'+sep+tail
                with self.subTest(raw=raw):
                    x=p(raw); self.assertEqual((x.integer_part,x.numerator,x.denominator),(2,1,2))
                    self.assertEqual(x.mixed_separator,sep); self.assertEqual(x.original,raw)
                    self.assertEqual(x.exact,Fraction(5,2))
        for raw in ('2½','2¹⁄₂'):
            x=p(raw); self.assertEqual(x.integer_part,2); self.assertIsNone(x.mixed_separator)
        self.assertEqual(p('21/2').numerator,21); self.assertIsNone(p('21/2').integer_part)
        self.assertNotEqual(p('21/2').exact,p('2½').exact)

    def test_typographic_multiple_digits(self):
        x=p('¹²⁄₂₅'); self.assertEqual((x.numerator,x.denominator),(12,25))
        self.assertEqual(x.notation,'typographic'); self.assertEqual(x.fraction_separator,'⁄')
        self.assertEqual(p('3⁄4').fraction_separator,'⁄')
        self.assertEqual(p('3/4').fraction_separator,'/')

    def test_locale_independence(self):
        for locale in LOCALES:
            self.assertEqual(verbalize_fraction(p('2\u202f1⁄2',locale)),'дві цілих одна друга')

    def test_sign_and_exact_rational(self):
        for raw,expected,word in [('+1/2',Fraction(1,2),'плюс одна друга'),('-3/4',Fraction(-3,4),'мінус три четвертих'),('−2½',Fraction(-5,2),'мінус дві цілих одна друга'),('−0/5',Fraction(0),'мінус нуль п’ятих'),('+2 3/4',Fraction(11,4),'плюс дві цілих три четвертих')]:
            x=p(raw); self.assertEqual(x.exact,expected); self.assertEqual(x.sign,raw[0]); self.assertEqual(verbalize_fraction(x),word)

    def test_source_structure_not_reduced(self):
        x=p('6/8'); self.assertEqual(x.exact,Fraction(3,4)); self.assertEqual(x.attributes()['semantic_value'],'3/4')
        self.assertEqual(verbalize_fraction(x),'шість восьмих')
        self.assertEqual(verbalize_fraction(x,policy='SIMPLIFY_VALUE'),'три четвертих')
        self.assertEqual((x.numerator,x.denominator),(6,8)); self.assertEqual(x.number_type,'FRACTION')
        self.assertEqual(v('2 2/4',policy='SIMPLIFY_VALUE'),'дві цілих одна друга')
        self.assertEqual(v('7/4',policy='SIMPLIFY_VALUE'),'сім четвертих')
        with self.assertRaisesRegex(ValueError,'unsupported_integral_simplification'): v('5/5',policy='SIMPLIFY_VALUE')

    def test_fractional_direct_fixtures(self):
        cases={'1/2':'одна друга','1/3':'одна третя','1/4':'одна четверта','2/3':'дві третіх',
               '3/4':'три четвертих','0/5':'нуль п’ятих','↉':'нуль третіх','5/5':'п’ять п’ятих',
               '5/3':'п’ять третіх','7/4':'сім четвертих','1/100':'одна сота','11/25':'одинадцять двадцять п’ятих',
               '21/25':'двадцять одна двадцять п’ята','125/256':'сто двадцять п’ять двісті п’ятдесят шостих',
               '1 1/2':'одна ціла одна друга','2 3/4':'дві цілих три четвертих','21 2/3':'двадцять одна ціла дві третіх',
               '5 1/2':'п’ять цілих одна друга','2/4':'дві четвертих'}
        for raw,expected in cases.items():
            with self.subTest(raw=raw): self.assertEqual(v(raw),expected)

    def test_six_cases_from_specification(self):
        singular=('одна третя','однієї третьої','одній третій','одну третю','однією третьою','одній третій')
        plural=('дві третіх','двох третіх','двом третім','дві третіх','двома третіми','двох третіх')
        for case,s,pl in zip(Case,singular,plural):
            self.assertEqual(v('1/3',case=case),s); self.assertEqual(v('2/3',case=case),pl)

    def test_mixed_oblique_and_conjunction(self):
        self.assertEqual(v('2 3/4',case='genitive'),'двох цілих трьох четвертих')
        self.assertEqual(v('2 3/4',case='instrumental'),'двома цілими трьома четвертими')
        self.assertEqual(v('2 3/4',conjunction=True),'дві цілих і три четвертих')
        self.assertEqual(v('1 1/3',case='accusative'),'одну цілу одну третю')

    def test_natural_common(self):
        for raw,expected in [('1/2','половина'),('1/3','третина'),('1/4','чверть'),('2/3','дві третини'),('3/4','три чверті'),('2/4','дві чверті')]:
            self.assertEqual(v(raw,mode='NATURAL'),expected)
        self.assertEqual(v('3/4',mode='NATURAL',case='genitive'),'трьох чвертей')
        self.assertEqual(v('1/2',mode='NATURAL',case='instrumental'),'половиною')
        self.assertEqual(v('2/3',mode='NATURAL',case='dative'),'двом третинам')
        self.assertEqual(v('2/4',mode='NATURAL',policy='SIMPLIFY_VALUE'),'половина')
        self.assertEqual(v('4/8',mode='NATURAL',policy='SIMPLIFY_VALUE'),'половина')
        with self.assertRaisesRegex(ValueError,'unsupported_natural_reading'): v('4/8',mode='NATURAL')

    def test_natural_mixed_gender_explicit(self):
        for case in Case:
            for gender,expected in [('m','півтора'),('n','півтора'),('f','півтори')]:
                self.assertEqual(v('1½',mode='NATURAL',gender=gender,case=case),expected)
        self.assertEqual(v('2½',mode='NATURAL',gender='m'),'два з половиною')
        self.assertEqual(v('2¼',mode='NATURAL',gender='f'),'дві з чвертю')
        self.assertEqual(v('2½',mode='NATURAL',gender='m',case='genitive'),'двох з половиною')
        with self.assertRaisesRegex(ValueError,'unresolved_gender'): v('1½',mode='NATURAL')
        with self.assertRaisesRegex(ValueError,'unsupported_natural_reading'): v('2¾',mode='NATURAL',gender='m')

    def test_invalid_policy_or_features(self):
        for features in (dict(mode='SEPARATOR_BASED'),dict(policy='EXPAND_VALUE'),dict(conjunction=True),dict(case='vocative'),dict(gender='x'),dict(animate='yes')):
            with self.subTest(features=features),self.assertRaises(ValueError): v('1/2',**features)
        with self.assertRaisesRegex(ValueError,'invalid_conjunction_option'): v('2½',mode='NATURAL',gender='m',conjunction=True)

    def test_invalid_or_deferred_input(self):
        cases={'1/0':'zero_denominator','0 1/2':'nonstandard_mixed_number','2 5/4':'nonstandard_mixed_number',
               '2 0/4':'nonstandard_mixed_number','2↉':'nonstandard_mixed_number','01/2':'fraction_leading_zero_unresolved',
               '1/02':'fraction_leading_zero_unresolved','1/1000000000000000':'fraction_component_out_of_scope'}
        for raw,code in cases.items():
            with self.subTest(raw=raw), self.assertRaisesRegex(ParseError,code): p(raw)
        for raw in ('1 / 2','1∕2','⅟12','1/-2','1//2','1/','1/2 млн','1–2½','0,5','1  1/2','1,000/2','¹/₂'):
            with self.subTest(raw=raw),self.assertRaises(ParseError): p(raw)

    def test_constructed_value_validation(self):
        for args in ((-1,2),(1,0),(True,2),(1,MAX_COMPONENT+1),(1,2,0),(3,2,2),(1,2,None,'±'),(None,2)):
            with self.subTest(args=args),self.assertRaises(ParseError): FractionValue(*args)
        x=FractionValue(MAX_COMPONENT,MAX_COMPONENT); self.assertEqual(x.exact,Fraction(1))
        self.assertTrue(verbalize_fraction(x))
        self.assertEqual(verbalize(p('3/4')),'три четвертих')

    def test_conservative_scanner_no_class_commitment(self):
        # No general class inference: all known examples remain intact, with a trace.
        cases=['1/2','12/05','1/2026','31/12/2026','1/0','2½','↉','2¹⁄₂','2\u20601⁄2','1–2½','½–¾',
               '1/2–3/4 млн','1/2 кг','2½ години','1/-2','1 / 2','⅟12','−2 1/2','−0/5','1/','1//2','1∕2','0,5–3/4']
        for raw in cases:
            with self.subTest(raw=raw):
                text='🙂 '+raw+'.'; r=Normalizer().normalize(text)
                self.assertEqual(r.text,text); self.assertEqual(len(r.trace),1)
                t=r.trace[0]; self.assertEqual(t.status,'unresolved'); self.assertEqual(t.original,raw)
                self.assertEqual(text[t.start:t.end],raw)

    def test_rational_arithmetic_grid(self):
        # 50 numerators × 40 denominators × 3 signs × 3 locales = 18,000
        # Exact value oracle by cross-multiplication, including unreduced and zero values.
        count=0
        for n in range(50):
            for d in range(1,41):
                for sign in ('','+','−'):
                    for locale in LOCALES:
                        raw=f'{sign}{n}/{d}'; x=p(raw,locale)
                        a,b=x.exact.as_integer_ratio()
                        self.assertEqual(a*d,(-n if sign=='−' else n)*b)
                        self.assertEqual((x.numerator,x.denominator,x.sign),(n,d,sign))
                        count+=1
        self.assertEqual(count,18000)

    def test_structural_verbalization_grid(self):
        # 51×50×6 = 15,300 candidate generations: no digit leakage or mutation.
        count=0
        for n in range(51):
            for d in range(1,51):
                x=FractionValue(n,d)
                for case in Case:
                    out=verbalize_fraction(x,case=case)
                    self.assertTrue(out); self.assertFalse(any(c.isdigit() for c in out))
                    self.assertEqual((x.numerator,x.denominator),(n,d)); count+=1
        self.assertEqual(count,15300)
