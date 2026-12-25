"""Candidate reference checks, not a linguistically independent gold dataset."""
import json
import tempfile
import unittest
from pathlib import Path

from rule_based import Normalizer
from rule_based.locales import LOCALES
from rule_based.parsing.numeric import parse_number
from rule_based.resources import ROOT, load_cardinal_morphology
from rule_based.verbalization.cardinal import cardinal, verbalize_cardinal, MAX_CARDINAL
from rule_based.verbalization.morphology import Case


class CardinalMorphologyTests(unittest.TestCase):
    def test_one_gender_case(self):
        references = {
            'm': ('один', 'одного', 'одному', 'один', 'одним', 'одному'),
            'f': ('одна', 'однієї', 'одній', 'одну', 'однією', 'одній'),
            'n': ('одне', 'одного', 'одному', 'одне', 'одним', 'одному'),
        }
        for gender, expected in references.items():
            for case, word in zip(Case, expected):
                with self.subTest(gender=gender, case=case):
                    self.assertEqual(cardinal(1, gender, case=case, animate=False), word)

    def test_zero(self):
        for case, expected in zip(Case, ('нуль','нуля','нулю','нуль','нулем','нулі')):
            self.assertEqual(cardinal(0,case=case), expected)

    def test_two_to_eight(self):
        refs = {2:('двох','двом','двома','двох'),3:('трьох','трьом','трьома','трьох'),4:('чотирьох','чотирьом','чотирма','чотирьох'),5:('п’яти','п’ятьом','п’ятьма','п’яти'),6:('шести','шістьом','шістьма','шести'),7:('семи','сімом','сьома','семи'),8:('восьми','вісьмом','вісьма','восьми')}
        for value, forms in refs.items():
            for case, expected in zip((Case.GEN,Case.DAT,Case.INS,Case.LOC), forms):
                with self.subTest(value=value,case=case):
                    self.assertEqual(cardinal(value,case=case),expected)

    def test_tens_and_hundreds(self):
        refs={9:('дев’яти','дев’ятьом','дев’ятьма','дев’яти'), 11:('одинадцяти','одинадцятьом','одинадцятьма','одинадцяти'),20:('двадцяти','двадцятьом','двадцятьма','двадцяти'),30:('тридцяти','тридцятьом','тридцятьма','тридцяти'),40:('сорока',)*4,50:('п’ятдесяти','п’ятдесятьом','п’ятдесятьма','п’ятдесяти'),80:('вісімдесяти','вісімдесятьом','вісімдесятьма','вісімдесяти'),90:('дев’яноста',)*4,100:('ста',)*4,200:('двохсот','двомстам','двомастами','двохстах'),300:('трьохсот','трьомстам','трьомастами','трьохстах'),400:('чотирьохсот','чотирьомстам','чотирмастами','чотирьохстах'),500:('п’ятисот','п’ятистам','п’ятьмастами','п’ятистах'),600:('шестисот','шестистам','шістьмастами','шестистах'),700:('семисот','семистам','сімомастами','семистах'),800:('восьмисот','восьмистам','вісьмастами','восьмистах'),900:('дев’ятисот','дев’ятистам','дев’ятьмастами','дев’ятистах')}
        for value, forms in refs.items():
            for case, expected in zip((Case.GEN,Case.DAT,Case.INS,Case.LOC),forms):
                with self.subTest(value=value,case=case):
                    self.assertEqual(cardinal(value,case=case),expected)

    def test_compound_cardinal(self):
        refs=('сто двадцять п’ять','ста двадцяти п’яти','ста двадцятьом п’ятьом','сто двадцять п’ять','ста двадцятьма п’ятьма','ста двадцяти п’яти')
        for case, expected in zip(Case,refs):
            self.assertEqual(cardinal(125,case=case,animate=False),expected)
        # §105(6), candidate derived from official example; source uses another case form for some contexts.
        self.assertEqual(cardinal(478659,case='genitive'), 'чотирьохсот сімдесяти восьми тисяч шестисот п’ятдесяти дев’яти')

    def test_accusative_animacy(self):
        for value, gender, animate, expected in [(1,'m',True,'одного'),(1,'m',False,'один'),(1,'f',True,'одну'),(2,'f',False,'дві'),(2,'f',True,'двох'),(23,'m',True,'двадцять трьох'),(104,'m',True,'сто чотирьох'),(21,'m',True,'двадцять одного'),(22,'m',False,'двадцять два'),(2002,'m',True,'дві тисячі двох'),(2000,'m',True,'дві тисячі')]:
            with self.subTest(value=value,gender=gender,animate=animate):
                self.assertEqual(cardinal(value,gender,case='accusative',animate=animate),expected)

    def test_scale_singular_and_plural(self):
        refs=[(1000,'genitive','однієї тисячі'),(2000,'genitive','двох тисяч'),(21000,'dative','двадцятьом одній тисячі'),(1000,'accusative','одну тисячу'),(5000,'instrumental','п’ятьма тисячами'),(1000000,'locative','одному мільйоні'),(2000000,'dative','двом мільйонам'),(11000000,'genitive','одинадцяти мільйонів'),(1000000000,'instrumental','одним мільярдом'),(1000000000000,'genitive','одного трильйона'),(2000000000000,'locative','двох трильйонах'),(2001,'genitive','двох тисяч одного')]
        for value,case,expected in refs:
            with self.subTest(value=value,case=case):
                self.assertEqual(cardinal(value,case=case),expected)

    def test_scale_gender_separated_from_external_gender(self):
        self.assertEqual(cardinal(2001,'f'),'дві тисячі одна')
        self.assertEqual(cardinal(2001,'n'),'дві тисячі одне')
        self.assertEqual(cardinal(2000002,'f'),'два мільйони дві')
        self.assertEqual(cardinal(2001,'f',case='genitive'),'двох тисяч однієї')

    def test_signs_and_locales(self):
        for raw, locale, expected in [('+125','uk-UA','плюс ста двадцяти п’яти'),('−0','uk-UA','мінус нуля'),('-1,250','en-US','мінус однієї тисячі двохсот п’ятдесяти'),('+1\u202f250','uk-UA','плюс однієї тисячі двохсот п’ятдесяти')]:
            v=parse_number(raw,LOCALES[locale]); self.assertEqual(verbalize_cardinal(v,case='genitive'),expected)
        with self.assertRaisesRegex(ValueError,'expected_integer_value'):
            verbalize_cardinal(parse_number('1,50',LOCALES['uk-UA']))

    def test_invalid_or_unknown_grammatical_features(self):
        for value, kwargs, reason in [(1,{'gender':None},'unresolved_gender'),(2,{'gender':None},'unresolved_gender'),(2,{'case':'accusative'},'unresolved_animacy'),(21,{'case':'accusative'},'unresolved_animacy'),(5,{'case':None},'unknown_or_unsupported_case'),(5,{'case':'vocative'},'unknown_or_unsupported_case'),(5,{'gender':'x'},'unknown_or_unsupported_gender'),(5,{'animate':1},'invalid_animacy')]:
            with self.subTest(value=value,kwargs=kwargs), self.assertRaisesRegex(ValueError,reason):
                cardinal(value,**kwargs)
        self.assertEqual(cardinal(5,gender=None),'п’ять')
        self.assertEqual(cardinal(2,gender=None,case='genitive'),'двох')

    def test_all_triplets_all_cases(self):
        # Structural smoke test, not linguistic accuracy: 1000 x 6 x 3 x 2 = 36000 calls.
        for n in range(1000):
            for case in Case:
                for gender in ('m','f','n'):
                    for animate in (False,True):
                        result=cardinal(n,gender,case=case,animate=animate)
                        self.assertTrue(result and not any(c.isdigit() for c in result) and result == ' '.join(result.split()))

    def test_magnitude_boundaries(self):
        for n in (999,1000,1001,999999,1000000,1000001,10**9,10**12,MAX_CARDINAL):
            for case in Case:
                self.assertTrue(cardinal(n,case=case,animate=False))
        for bad in (-1,MAX_CARDINAL+1,True,1.5):
            with self.assertRaisesRegex(ValueError,'integer_out_of_scope'):
                cardinal(bad)

    def test_resource_validation(self):
        data=json.loads((ROOT/'cardinal_morphology.json').read_text()); del data['oblique']['200']
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'broken.json'; p.write_text(json.dumps(data))
            with self.assertRaisesRegex(ValueError,'invalid oblique paradigms'):
                load_cardinal_morphology(path=p)

    def test_existing_engine_uses_same_direct_renderer(self):
        norm=Normalizer()
        self.assertEqual(norm.normalize('125').text,cardinal(125))
        self.assertEqual(norm.normalize('22 кг').text,'двадцять два кілограми')
        self.assertEqual(norm.normalize('1,50 кг').text,'одна ціла п’ятдесят сотих кілограма')

if __name__ == '__main__':
    unittest.main()
