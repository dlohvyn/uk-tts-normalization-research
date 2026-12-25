"""Source-derived examples and engineering probes; not independent gold data."""
import json
import tempfile
import unittest
from pathlib import Path

from rule_based import Normalizer
from rule_based.locales import LOCALES
from rule_based.parsing.numeric import parse_number
from rule_based.resources import ROOT, load_ordinal_morphology
from rule_based.verbalization.adjective import AdjectiveCase
from rule_based.verbalization.cardinal import MAX_CARDINAL
from rule_based.verbalization.ordinal import ordinal, verbalize_ordinal


class OrdinalMorphologyTests(unittest.TestCase):
    def test_hard_paradigm(self):
        refs = {'m': ('п’ятий','п’ятого','п’ятому','п’ятий','п’ятим','п’ятому','п’ятий'),
                'f': ('п’ята','п’ятої','п’ятій','п’яту','п’ятою','п’ятій','п’ята'),
                'n': ('п’яте','п’ятого','п’ятому','п’яте','п’ятим','п’ятому','п’яте'),
                'pl': ('п’яті','п’ятих','п’ятим','п’яті','п’ятими','п’ятих','п’яті')}
        for slot, words in refs.items():
            for case, word in zip(AdjectiveCase, words):
                with self.subTest(slot=slot,case=case):
                    self.assertEqual(ordinal(5, None if slot=='pl' else slot, case=case,
                        number='plural' if slot=='pl' else 'singular',animate=False), word)

    def test_soft_paradigm(self):
        refs = {'m': ('третій','третього','третьому','третій','третім','третьому','третій'),
                'f': ('третя','третьої','третій','третю','третьою','третій','третя'),
                'n': ('третє','третього','третьому','третє','третім','третьому','третє'),
                'pl': ('треті','третіх','третім','треті','третіми','третіх','треті')}
        for slot, words in refs.items():
            for case, word in zip(AdjectiveCase, words):
                with self.subTest(slot=slot,case=case):
                    self.assertEqual(ordinal(3,None if slot=='pl' else slot,case=case,
                        number='plural' if slot=='pl' else 'singular',animate=False),word)

    def test_basic_atoms(self):
        refs={0:'нульовий',1:'перший',2:'другий',3:'третій',4:'четвертий',5:'п’ятий',6:'шостий',7:'сьомий',8:'восьмий',9:'дев’ятий',10:'десятий',11:'одинадцятий',12:'дванадцятий',13:'тринадцятий',14:'чотирнадцятий',15:'п’ятнадцятий',16:'шістнадцятий',17:'сімнадцятий',18:'вісімнадцятий',19:'дев’ятнадцятий',20:'двадцятий',30:'тридцятий',40:'сороковий',50:'п’ятдесятий',60:'шістдесятий',70:'сімдесятий',80:'вісімдесятий',90:'дев’яностий',100:'сотий',200:'двохсотий',300:'трьохсотий',400:'чотирьохсотий',500:'п’ятисотий',600:'шестисотий',700:'семисотий',800:'восьмисотий',900:'дев’ятисотий'}
        for n, word in refs.items():
            with self.subTest(n=n): self.assertEqual(ordinal(n),word)

    def test_multiword_last_only(self):
        for n, expected in [(21,'двадцять першого'),(23,'двадцять третього'),(101,'сто першого'),(125,'сто двадцять п’ятого'),(999,'дев’ятсот дев’яносто дев’ятого'),(1991,'тисяча дев’ятсот дев’яносто першого'),(2001,'дві тисячі першого'),(3005,'три тисячі п’ятого')]:
            with self.subTest(n=n): self.assertEqual(ordinal(n,case='genitive'),expected)
        self.assertEqual(ordinal(23,'n'),'двадцять третє')
        self.assertEqual(ordinal(125,'f',case='accusative'),'сто двадцять п’яту')

    def test_scale_compounds(self):
        refs={1000:'тисячний',2000:'двохтисячний',3000:'трьохтисячний',10000:'десятитисячний',530000:'п’ятсоттридцятитисячний',1000000:'мільйонний',2000000:'двохмільйонний',35000000:'тридцятип’ятимільйонний',65000000:'шістдесятип’ятимільйонний',4000000000:'чотирьохмільярдний',7000000000:'семимільярдний',1003000:'мільйон трьохтисячний',1004000000:'мільярд чотирьохмільйонний',10**12:'трильйонний',21000:'двадцятиоднотисячний',100000:'стотисячний'}
        for n, expected in refs.items():
            with self.subTest(n=n): self.assertEqual(ordinal(n),expected)
        self.assertEqual(ordinal(35000000,'f',case='genitive'),'тридцятип’ятимільйонної')
        self.assertEqual(ordinal(1003000,case='locative'),'мільйон трьохтисячному')

    def test_animacy(self):
        for n in (3,5,23,125,2000):
            for gender,number in [('m','singular'),(None,'plural')]:
                for animate,other in [(True,'genitive'),(False,'nominative')]:
                    self.assertEqual(ordinal(n,gender,case='accusative',number=number,animate=animate),ordinal(n,gender,case=other,number=number))
                with self.assertRaisesRegex(ValueError,'unresolved_animacy'):
                    ordinal(n,gender,case='accusative',number=number)
        self.assertEqual(ordinal(3,'f',case='accusative'),'третю')
        self.assertEqual(ordinal(3,'n',case='accusative'),'третє')

    def test_locative_variants(self):
        for n,long,short in [(5,'п’ятому','п’ятім'),(23,'двадцять третьому','двадцять третім')]:
            for gender in ('m','n'):
                self.assertEqual(ordinal(n,gender,case='locative'),long)
                self.assertEqual(ordinal(n,gender,case='locative',short_locative=True),short)
        for kwargs in [{'case':'genitive'},{'case':'locative','gender':'f'},{'case':'locative','number':'plural'}]:
            with self.assertRaisesRegex(ValueError,'invalid_locative_variant'): ordinal(5,short_locative=True,**kwargs)

    def test_numeric_bridge(self):
        for raw,loc in [('1\u00a0250','uk-UA'),('1,250','en-US'),('1,250','en-GB')]:
            self.assertEqual(verbalize_ordinal(parse_number(raw,LOCALES[loc])),'тисяча двісті п’ятдесятий')
        for raw in ['+125','−125','1,5']:
            with self.assertRaisesRegex(ValueError,'expected_unsigned_integer_ordinal'):
                verbalize_ordinal(parse_number(raw,LOCALES['uk-UA']))

    def test_invalid_features_and_magnitude(self):
        for n in (-1, MAX_CARDINAL+1, True, 1.5):
            with self.assertRaisesRegex(ValueError,'ordinal_out_of_scope'): ordinal(n)
        for kwargs,reason in [({'gender':None},'unresolved_gender'),({'gender':'x'},'unknown_or_unsupported_gender'),({'case':'x'},'unknown_or_unsupported_case'),({'number':'dual'},'unknown_or_unsupported_number'),({'animate':1},'invalid_animacy')]:
            with self.assertRaisesRegex(ValueError,reason): ordinal(3,**kwargs)
        self.assertTrue(ordinal(MAX_CARDINAL))

    def test_resource_validation(self):
        for kind in ('missing','bad_group','bad_override'):
            d=json.loads((ROOT/'ordinal_morphology.json').read_text())
            if kind=='missing': del d['atoms']['3']
            if kind=='bad_group': d['atoms']['3']['group']='hard'
            if kind=='bad_override': d['compound_prefix_overrides']['1']='one'
            with tempfile.TemporaryDirectory() as tmp:
                p=Path(tmp)/'ordinal.json'; p.write_text(json.dumps(d),encoding='utf-8')
                with self.assertRaises(ValueError): load_ordinal_morphology(p)

    def test_structural_grid(self):
        # 1000 x 7 x 4 x 2 = 56,000 calls. Not linguistic gold accuracy.
        for n in range(1000):
            for case in AdjectiveCase:
                for gender,number in [('m','singular'),('f','singular'),('n','singular'),(None,'plural')]:
                    for animate in (False,True):
                        s=ordinal(n,gender,case=case,number=number,animate=animate)
                        self.assertTrue(s and not any(c.isdigit() for c in s) and s==' '.join(s.split()))

    def test_scale_structural_grid(self):
        # 999 x 4 = 3996 calls; not proof of the unreviewed compound forms.
        for index in range(1,5):
            for coefficient in range(1,1000):
                s=ordinal(coefficient*1000**index)
                self.assertTrue(s and ' ' not in s and s.endswith('ний'))

    def test_sentence_scanner_unchanged(self):
        for s in ['5-й поверх','21st','3-тисячний','125-го учасника','у XXI розділі']:
            self.assertEqual(Normalizer().normalize(s).text,s)

if __name__=='__main__': unittest.main()
