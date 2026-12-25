import json
from pathlib import Path
import tempfile
import unittest
import re
from rule_based import Normalizer
from rule_based.locales import LOCALES
from rule_based.patterns import alternatives, integer, decimal
from rule_based.parsing.numeric import parse_number
from rule_based.resources import ROOT
from rule_based.verbalization.numeric import cardinal, agreement

class Patterns(unittest.TestCase):
    def test_literal_escape(self):
        p = alternatives(['м', 'м.', 'm/s', 'a+b'])
        for v in ['м', 'м.', 'm/s', 'a+b']:
            self.assertIsNotNone(re.fullmatch(p, v))
        self.assertIsNone(re.fullmatch(p, 'aaab'))

    def test_integer_locales(self):
        for name, values in {'uk-UA':['1 250','1\u00a0250','1\u202f250'], 'en-US':['1,250'], 'en-GB':['1,250']}.items():
            for v in values:
                with self.subTest(locale=name,value=v):
                    self.assertIsNotNone(re.fullmatch(integer(LOCALES[name]), v))
        self.assertIsNone(re.fullmatch(integer(LOCALES['uk-UA']), '1 25'))
        self.assertIsNone(re.fullmatch(integer(LOCALES['uk-UA']), '1 234\u202f567'))

    def test_decimal_locales(self):
        self.assertIsNotNone(re.fullmatch(decimal(LOCALES['uk-UA']), '1 250,50'))
        self.assertIsNotNone(re.fullmatch(decimal(LOCALES['en-US']), '1,250.50'))
        self.assertIsNone(re.fullmatch(decimal(LOCALES['uk-UA']), '1.50'))

    def test_precision(self):
        v = parse_number('−1\u202f250,0500', LOCALES['uk-UA'])
        self.assertEqual((v.sign,v.integer,v.fractional_digits), ('−',1250,'0500'))

    def test_invalid(self):
        for raw in ['007','1 25','1.50','1,12345','1000000000000000']:
            with self.subTest(raw=raw), self.assertRaises(ValueError):
                parse_number(raw, LOCALES['uk-UA'])

class Verbalization(unittest.TestCase):
    def test_cardinals(self):
        for n, expected in [(0,'нуль'),(125,'сто двадцять п’ять'),(1001,'одна тисяча один'),(21000,'двадцять одна тисяча'),(1000000,'один мільйон'),(2000000,'два мільйони')]:
            with self.subTest(n=n):
                self.assertEqual(cardinal(n),expected)
    def test_gender(self):
        self.assertEqual(cardinal(22,'f'),'двадцять дві')
        self.assertEqual(cardinal(21,'n'),'двадцять одне')
    def test_agreement(self):
        for n, form in [(1,'one'),(2,'few'),(5,'many'),(11,'many'),(12,'many'),(21,'one'),(24,'few'),(112,'many')]:
            self.assertEqual(agreement(n),form)

class Engine(unittest.TestCase):
    def setUp(self):
        self.n=Normalizer()
    def test_cardinal(self):
        self.assertEqual(self.n.normalize('Було 125 учасників.').text,'Було сто двадцять п’ять учасників.')
    def test_measure(self):
        for raw, spoken in [('1 кг','один кілограм'),('2 кг','два кілограми'),('11 кг','одинадцять кілограмів'),('21 кг','двадцять один кілограм'),('5kg','п’ять кілограмів'),('0 кг','нуль кілограмів')]:
            with self.subTest(raw=raw):
                self.assertEqual(self.n.normalize(raw).text,spoken)
    def test_decimal(self):
        for raw, spoken in [('1,50','одна ціла п’ятдесят сотих'),('0,05','нуль цілих п’ять сотих'),('2,1','дві цілих одна десята'),('−0,00','мінус нуль цілих нуль сотих')]:
            with self.subTest(raw=raw):
                self.assertEqual(self.n.normalize(raw).text,spoken)
    def test_decimal_measure(self):
        self.assertEqual(self.n.normalize('1,50 кг').text,'одна ціла п’ятдесят сотих кілограма')
    def test_locale_contrast(self):
        for name in ('en-US','en-GB'):
            self.assertEqual(Normalizer(name).normalize('1,250.50 kg').text,self.n.normalize('1 250,50 кг').text)
        self.assertNotEqual(self.n.normalize('1,250').text,Normalizer('en-US').normalize('1,250').text)
    def test_guards(self):
        for raw in ['31.02.2026','12:30','5–7 кг','5 кг/м','5 м²','5 кг·м/с²','5 м2','00725','$12.50','23-тю','1 25','.5','5xyz','1,12345','1000000000000000','1/2','5 грн','5 млн','22 с']:
            with self.subTest(raw=raw):
                r=self.n.normalize(raw)
                self.assertEqual(r.text,raw)
                self.assertEqual(len(r.trace),1)
                self.assertEqual(r.trace[0].status,'unresolved')
    def test_unicode_and_offsets(self):
        text='🙂 Маса — 5\u202fкг; довжина — 2 м.'
        r=self.n.normalize(text)
        self.assertEqual(r.text,'🙂 Маса — п’ять кілограмів; довжина — два метри.')
        for t in r.trace:
            self.assertEqual(text[t.start:t.end],t.original)
    def test_no_change(self):
        self.assertEqual(self.n.normalize('Звичайний текст.').text,'Звичайний текст.')
    def test_idempotence_sample(self):
        r=self.n.normalize('Маса — 5 кг.').text
        self.assertEqual(self.n.normalize(r).text,r)
    def test_data_only_extension(self):
        data=json.loads((ROOT/'units.json').read_text(encoding='utf-8'))
        data['kilometer']={'aliases':['км','km','kilom'],'gender':'m','one':'кілометр','few':'кілометри','many':'кілометрів','decimal':'кілометра'}
        with tempfile.TemporaryDirectory() as folder:
            p=Path(folder)/'units.json';p.write_text(json.dumps(data,ensure_ascii=False),encoding='utf-8')
            n=Normalizer(units_path=p)
            self.assertEqual(n.normalize('5 kilom').text,'п’ять кілометрів')
            self.assertEqual(n.normalize('1,50 km').text,'одна ціла п’ятдесят сотих кілометра')
    def test_duplicate_alias_rejected(self):
        data=json.loads((ROOT/'units.json').read_text(encoding='utf-8'))
        data['second']['aliases'].append('кг')
        with tempfile.TemporaryDirectory() as folder:
            p=Path(folder)/'units.json';p.write_text(json.dumps(data),encoding='utf-8')
            with self.assertRaises(ValueError):
                Normalizer(units_path=p)
    @unittest.expectedFailure
    def test_known_gap_genitive(self):
        self.assertEqual(self.n.normalize('Не вистачало 125 гривень.').text,'Не вистачало ста двадцяти п’яти гривень.')
    @unittest.expectedFailure
    def test_known_gap_digit_context(self):
        self.assertEqual(self.n.normalize('Введіть код 12345.').text,'Введіть код 12345.')
    @unittest.expectedFailure
    def test_known_gap_unknown_spaced_unit(self):
        self.assertEqual(self.n.normalize('Маса 5 кгм.').text,'Маса 5 кгм.')

if __name__=='__main__':
    unittest.main()
