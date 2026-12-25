import json
import tempfile
import unittest
from pathlib import Path
from rule_based import Normalizer
from rule_based.locales import LOCALES
from rule_based.parsing.numeric import parse_number
from rule_based.parsing.fraction import parse_fraction
from rule_based.parsing.quantities import parse_fraction_quantity
from rule_based.resources import load_units, load_nouns, ROOT
from rule_based.resources.nouns import make_noun
from rule_based.verbalization.morphology import Case
from rule_based.verbalization.quantity import (cardinal_noun_features, verbalize_count,
                                               verbalize_quantity)

UK = LOCALES['uk-UA']
U = load_units()
N = load_nouns()


class QuantityAgreement(unittest.TestCase):
    def test_cardinal_six_cases(self):
        expected = ['два метри','двох метрів','двом метрам','два метри',
                    'двома метрами','двох метрах']
        for case, target in zip(Case, expected):
            with self.subTest(case=case):
                self.assertEqual(verbalize_quantity(parse_number('2',UK),U['м'],case=case),target)

    def test_decimal_six_cases(self):
        # Canonical numeral variants from v0.3.2: -ьом dative permitted;
        # methodology MEASURE example uses the alternate п’яти.
        expected = ['дві цілих п’ять десятих метра','двох цілих п’яти десятих метра',
                    'двом цілим п’ятьом десятим метра','дві цілих п’ять десятих метра',
                    'двома цілими п’ятьма десятими метра','двох цілих п’яти десятих метра']
        for case,target in zip(Case,expected):
            self.assertEqual(verbalize_quantity(parse_number('2,5',UK),U['м'],case=case),target)

    def test_count_endings(self):
        for n, suffix in [(0,'кілограмів'),(1,'кілограм'),(2,'кілограми'),(4,'кілограми'),
                          (5,'кілограмів'),(11,'кілограмів'),(14,'кілограмів'),(21,'кілограм'),
                          (22,'кілограми'),(25,'кілограмів'),(101,'кілограм'),(112,'кілограмів')]:
            self.assertEqual(verbalize_count(n,U['кг']).split()[-1],suffix)

    def test_feminine_and_accusative(self):
        self.assertEqual(verbalize_count(22,N['UAH.major']),'двадцять дві гривні')
        self.assertEqual(verbalize_count(21,N['UAH.major'],case='accusative'),'двадцять одну гривню')
        self.assertEqual(verbalize_count(125,N['UAH.major'],case='instrumental'),'ста двадцятьма п’ятьма гривнями')

    def test_scale_and_zero_government(self):
        self.assertEqual(verbalize_count(1000,U['м'],case='instrumental'),'однією тисячею метрів')
        self.assertEqual(verbalize_count(0,U['м'],case='dative'),'нулю метрів')
        self.assertEqual(verbalize_count(1001,U['м'],case='dative'),'одній тисячі одному метру')

    def test_fraction_quantity(self):
        q=parse_fraction_quantity('3/4','л',UK,U)
        self.assertEqual(q.attributes()['number_type'],'FRACTION')
        self.assertEqual(q.attributes()['unit'],'liter')
        self.assertEqual(verbalize_quantity(q.value,q.unit),'три четвертих літра')
        self.assertEqual(verbalize_quantity(q.value,q.unit,case='instrumental'),'трьома четвертими літра')
        self.assertEqual(verbalize_quantity(parse_fraction('−2½',UK),U['м']),'мінус дві цілих одна друга метра')

    def test_precision_and_integral_simplification(self):
        v=parse_number('21,00',UK)
        self.assertEqual(verbalize_quantity(v,N['UAH.major']),'двадцять одна ціла нуль сотих гривні')
        self.assertEqual(verbalize_quantity(v,N['UAH.major'],policy='SIMPLIFY_VALUE'),'двадцять одна гривня')
        self.assertEqual(v.fractional_digits,'00')

    def test_natural_decimal_halves(self):
        for raw,noun,target in [('1,50',N['hour'],'півтори години'),('2,5',N['hour'],'дві з половиною години'),
                                ('5,5',U['м'],'п’ять з половиною метрів'),('−2,50',U['м'],'мінус два з половиною метри')]:
            with self.subTest(raw=raw):
                self.assertEqual(verbalize_quantity(parse_number(raw,UK),noun,mode='NATURAL',policy='SIMPLIFY_VALUE'),target)
        with self.assertRaisesRegex(ValueError,'natural_requires_simplify_value'):
            verbalize_quantity(parse_number('1,50',UK),U['м'],mode='NATURAL')
        with self.assertRaisesRegex(ValueError,'unresolved_natural_unit_case'):
            verbalize_quantity(parse_number('1,5',UK),U['м'],mode='NATURAL',policy='SIMPLIFY_VALUE',case='genitive')

    def test_natural_fraction_government(self):
        self.assertEqual(verbalize_quantity(parse_fraction('3¼',UK),U['л'],mode='NATURAL'),'три з чвертю літри')
        self.assertEqual(verbalize_quantity(parse_fraction('2/4',UK),U['л'],mode='NATURAL',policy='SIMPLIFY_VALUE'),'половина літра')
        self.assertEqual(verbalize_quantity(parse_fraction('3/4',UK),U['л'],mode='NATURAL',case='genitive'),'трьох чвертей літра')
        self.assertEqual(verbalize_quantity(parse_fraction('2/4',UK),U['л']),'дві четвертих літра')

    def test_monetary_groups_composition(self):
        expected=['дві гривні двадцять п’ять копійок','двох гривень двадцяти п’яти копійок',
                  'двом гривням двадцятьом п’ятьом копійкам','дві гривні двадцять п’ять копійок',
                  'двома гривнями двадцятьма п’ятьма копійками','двох гривнях двадцяти п’яти копійках']
        for case,target in zip(Case,expected):
            result=verbalize_count(2,N['UAH.major'],case=case)+' '+verbalize_count(25,N['UAH.minor'],case=case)
            self.assertEqual(result,target)

    def test_duration_groups_composition(self):
        self.assertEqual(verbalize_count(2,N['hour'],case='genitive')+' '+verbalize_count(30,N['minute'],case='genitive'),'двох годин тридцяти хвилин')
        self.assertEqual(verbalize_quantity(parse_number('1,5',UK),N['hour'],case='genitive'),'однієї цілої п’яти десятих години')
        self.assertEqual(verbalize_count(1,N['year']),'один рік')

    def test_indeclinable_and_multiword(self):
        self.assertEqual(verbalize_count(2,U['‰']),'дві проміле')
        self.assertEqual(verbalize_count(1,U['‰']),'одна проміле')
        self.assertEqual(verbalize_count(25,N['EUR.major'],case='instrumental'),'двадцятьма п’ятьма євро')
        self.assertEqual(verbalize_count(2,U['°C'],case='instrumental'),'двома градусами Цельсія')

    def test_explicit_separator_and_sign(self):
        self.assertEqual(verbalize_quantity(parse_number('−0,00',UK),U['кг']),'мінус нуль цілих нуль сотих кілограма')
        self.assertEqual(verbalize_quantity(parse_number('2,5',UK),U['кг'],mode='SEPARATOR_BASED'),'два кома п’ять кілограма')
        with self.assertRaises(ValueError):
            verbalize_quantity(parse_number('2,5',UK),U['кг'],mode='SEPARATOR_BASED',case='genitive')

    def test_animate_generic_noun(self):
        lex=make_noun('student',{'gender':'m','animate':True,'paradigm':{
            'singular':dict(zip((c.value for c in Case),['студент','студента','студентові','студента','студентом','студентові'])),
            'plural':dict(zip((c.value for c in Case),['студенти','студентів','студентам','студентів','студентами','студентах']))}})
        self.assertEqual(verbalize_count(21,lex,case='accusative'),'двадцять одного студента')
        self.assertEqual(verbalize_count(22,lex,case='accusative'),'двадцять двох студентів')

    def test_paradigm_validation_and_immutability(self):
        data=json.loads((ROOT/'quantity_nouns.json').read_text())
        data['hour']['paradigm']['plural'].pop('locative')
        with tempfile.TemporaryDirectory() as folder:
            p=Path(folder)/'nouns.json';p.write_text(json.dumps(data))
            with self.assertRaisesRegex(ValueError,'invalid noun paradigm'):load_nouns(p)
        with self.assertRaises(TypeError):N['hour'].paradigm['plural']['genitive']='invalid'

    def test_data_only_extension_and_legacy(self):
        raw=json.loads((ROOT/'units.json').read_text())
        raw['tonne']={'aliases':['т','t'],'gender':'f','paradigm':{
            'singular':dict(zip((c.value for c in Case),['тонна','тонни','тонні','тонну','тонною','тонні'])),
            'plural':dict(zip((c.value for c in Case),['тонни','тонн','тоннам','тонни','тоннами','тоннах']))}}
        with tempfile.TemporaryDirectory() as folder:
            p=Path(folder)/'units.json';p.write_text(json.dumps(raw)); units=load_units(p)
            self.assertEqual(Normalizer(units_path=p).normalize('22 т').text,'двадцять дві тонни')
            self.assertEqual(verbalize_count(22,units['т'],case='instrumental'),'двадцятьма двома тоннами')
        legacy=make_noun('legacy',{'gender':'f','one':'тонна','few':'тонни','many':'тонн','decimal':'тонни'})
        self.assertEqual(verbalize_count(5,legacy),'п’ять тонн')
        with self.assertRaisesRegex(ValueError,'missing_noun_paradigm'):
            verbalize_count(5,legacy,case='instrumental')

    def test_invalid_grammatical_options(self):
        for n in [-1,True,1.2,10**15]:
            with self.assertRaises(ValueError):cardinal_noun_features(n)
        with self.assertRaises(ValueError):verbalize_count(2,U['м'],case='vocative')
        with self.assertRaisesRegex(ValueError,'invalid_cardinal_options'):
            verbalize_quantity(parse_number('2',UK),U['м'],policy='SIMPLIFY_VALUE')

    def test_structural_matrix(self):
        # Bounded engineering checks, not independently annotated targets.
        nouns={u.id:u for u in U.values()}
        nouns.update(N)
        for noun in nouns.values():
            for case in Case:
                for n in (0,1,2,4,5,11,12,14,21,22,25,1000,1001,1002):
                    result=verbalize_count(n,noun,case=case)
                    self.assertTrue(result and not any(c.isdigit() for c in result))
                for raw in ('0,05','1,50','21,00'):
                    result=verbalize_quantity(parse_number(raw,UK),noun,case=case)
                    self.assertTrue(result and not any(c.isdigit() for c in result))
                for raw in ('1/3','2¾'):
                    result=verbalize_quantity(parse_fraction(raw,UK),noun,case=case)
                    self.assertTrue(result and not any(c.isdigit() for c in result))
