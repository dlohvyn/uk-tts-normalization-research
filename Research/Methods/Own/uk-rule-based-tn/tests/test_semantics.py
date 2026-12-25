import json
import random
import tempfile
import unittest
from decimal import Decimal
from pathlib import Path
from rule_based import Normalizer
from rule_based.locales import LOCALES
from rule_based.parsing.numeric import parse_number, ParseError
from rule_based.parsing.quantities import parse_quantity
from rule_based.resources import ROOT, load_units, load_numbers, read_json
from rule_based.verbalization.numeric import cardinal


class Semantics(unittest.TestCase):
    def test_exact_negative_zero(self):
        v = parse_number('−0,0000', LOCALES['uk-UA'])
        self.assertEqual(v.canonical, '-0.0000')
        self.assertTrue(v.exact.is_signed())
        self.assertEqual(v.exact.as_tuple().exponent, -4)
        self.assertEqual(v.attributes()['sign'], '−')

    def test_positive_sign_and_grouping(self):
        v = parse_number('+1\u202f250,0500', LOCALES['uk-UA'])
        self.assertEqual(v.canonical, '+1250.0500')
        self.assertEqual(v.grouping_separator, '\u202f')
        self.assertEqual(v.exact, Decimal('1250.0500'))
        self.assertEqual(v.scale, 4)

    def test_same_value_across_notation(self):
        for locale, raw in [('uk-UA','1 250,50'),('en-US','1,250.50'),('en-GB','1,250.50')]:
            v = parse_number(raw, LOCALES[locale])
            self.assertEqual((v.canonical,v.scale), ('1250.50',2))

    def test_locale_is_not_guessing(self):
        self.assertEqual(parse_number('1,250',LOCALES['uk-UA']).canonical,'1.250')
        self.assertEqual(parse_number('1,250',LOCALES['en-US']).canonical,'1250')

    def test_rejection_codes(self):
        for raw, code in [('001','leading_zero_or_digit_sequence'),('1 23','invalid_numeric_format'),('1,12345','precision_out_of_scope'),('1000000000000000','integer_out_of_scope'),('1 234\u202f567','invalid_numeric_format')]:
            with self.subTest(raw=raw), self.assertRaises(ParseError) as err:
                parse_number(raw, LOCALES['uk-UA'])
            self.assertEqual(err.exception.code,code)

    def test_billions(self):
        self.assertEqual(cardinal(2_000_000_005),'два мільярди п’ять')
        self.assertEqual(parse_number('999 999 999 999',LOCALES['uk-UA']).integer,999_999_999_999)

    def test_quantity_identity(self):
        q = parse_quantity('1,50','kg',LOCALES['uk-UA'],load_units())
        self.assertEqual(q.attributes()['unit'],'kilogram')
        self.assertEqual(q.attributes()['unit_alias'],'kg')
        self.assertEqual(q.attributes()['value'],'1.50')
        self.assertEqual(q.attributes()['scale'],2)
        with self.assertRaisesRegex(ParseError,'unknown_unit'):
            parse_quantity('5','unknown',LOCALES['uk-UA'],load_units())

    def test_trace_semantics(self):
        r=Normalizer().normalize('Маса — 1,50 кг.')
        self.assertEqual(r.trace[0].attributes['value'],'1.50')
        self.assertEqual(r.trace[0].attributes['unit'],'kilogram')
        self.assertEqual(r.trace[0].attributes['number_type'],'DECIMAL')
        self.assertIsNone(Normalizer().normalize('007').trace[0].attributes)

    def test_percent_and_case_sensitive_prefix(self):
        for raw, target, unit in [('5%','п’ять відсотків','percent'),('0,50 %','нуль цілих п’ятдесят сотих відсотка','percent'),('5 мВт','п’ять міліватів','milliwatt'),('5 МВт','п’ять мегаватів','megawatt'),('5 mW','п’ять міліватів','milliwatt'),('5 MW','п’ять мегаватів','megawatt')]:
            r=Normalizer().normalize(raw)
            self.assertEqual(r.text,target)
            self.assertEqual(r.trace[0].attributes['unit'],unit)

    def test_signed_range_and_arithmetic_guard(self):
        for raw in ['−5–−2 кг','5–−2 кг','5+7','5 × 7 см','5 - -2']:
            with self.subTest(raw=raw):
                r=Normalizer().normalize(raw)
                self.assertEqual(r.text,raw)
                self.assertEqual(len(r.trace),1)
                self.assertEqual(r.trace[0].status,'unresolved')

    def test_generated_roundtrips(self):
        rng=random.Random(42)
        for i in range(1000):
            whole=rng.randrange(10**12)
            fraction=''.join(str(rng.randrange(10)) for _ in range(rng.randrange(1,5)))
            sign=rng.choice(['','+','−'])
            expected=sign.replace('−','-')+str(whole)+'.'+fraction
            for name,group,sep in [('uk-UA','\u202f',','),('en-US',',','.'),('en-GB',',','.')]:
                raw=sign+format(whole,',').replace(',',group)+sep+fraction
                v=parse_number(raw,LOCALES[name])
                self.assertEqual(v.canonical,expected)
                self.assertEqual(v.scale,len(fraction))


class Lexicons(unittest.TestCase):
    def test_identity_and_immutability(self):
        units=load_units()
        self.assertIs(units['kg'],units['кг'])
        with self.assertRaises(TypeError):
            units['kg'].forms['one']='invalid'
        with self.assertRaises(TypeError):
            units['extra']=units['kg']

    def test_invalid_units(self):
        original=json.loads((ROOT/'units.json').read_text())
        for field,value in [('gender','unknown'),('aliases',[]),('aliases',[' ']),('aliases',[[]]),('one','')]:
            data=json.loads(json.dumps(original));data['kilogram'][field]=value
            with tempfile.TemporaryDirectory() as folder:
                p=Path(folder)/'bad.json';p.write_text(json.dumps(data))
                with self.assertRaises(ValueError):load_units(p)

    def test_duplicate_json_key(self):
        with tempfile.TemporaryDirectory() as folder:
            p=Path(folder)/'bad.json';p.write_text('{"a":1,"a":2}')
            with self.assertRaisesRegex(ValueError,'duplicate JSON key'):read_json(p)

    def test_invalid_number_resource(self):
        data=load_numbers();data['small'].pop()
        with tempfile.TemporaryDirectory() as folder:
            p=Path(folder)/'bad.json';p.write_text(json.dumps(data))
            with self.assertRaisesRegex(ValueError,'invalid number table'):load_numbers(p)

    def test_new_unit_entry_without_code_changes(self):
        data=json.loads((ROOT/'units.json').read_text())
        data['tonne']={'aliases':['т','t'],'gender':'f','one':'тонна','few':'тонни','many':'тонн','decimal':'тонни'}
        with tempfile.TemporaryDirectory() as folder:
            p=Path(folder)/'units.json';p.write_text(json.dumps(data))
            n=Normalizer(units_path=p)
            self.assertEqual(n.normalize('22 т').text,'двадцять дві тонни')
            self.assertEqual(n.normalize('1,50 t').text,'одна ціла п’ятдесят сотих тонни')
            self.assertEqual(n.normalize('22 т').trace[0].attributes['unit'],'tonne')
