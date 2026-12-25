import unittest
from rule_based import core_normalizer, Normalizer
from rule_based.locales import LOCALES
from rule_based.parsing.numeric import parse_number
from rule_based.verbalization.decimal import verbalize_decimal

class CoreNumericTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.n={l:core_normalizer(l) for l in LOCALES}
    def check(self,s,expected,c,loc='uk-UA',meta=None):
        r=self.n[loc].normalize(s);self.assertEqual(r.text,expected,s)
        self.assertEqual(len(r.trace),1,s);t=r.trace[0]
        self.assertEqual(s[t.start:t.end],t.original);self.assertEqual(t.status,'resolved');self.assertTrue(t.rule_id.startswith(c+'.'))
        self.assertEqual(s[:t.start]+t.replacement+s[t.end:],r.text)
        for k,v in (meta or {}).items():self.assertEqual(t.attributes[k],v)
    def preserve(self,s,loc='uk-UA'):
        r=self.n[loc].normalize(s);self.assertEqual(r.text,s);self.assertFalse(any(t.status=='resolved' for t in r.trace))
    def test_gender(self):
        for s,t in [('Надійшла 21 заявка','Надійшла двадцять одна заявка'),('1 вікно','одне вікно'),('2 книги','дві книги')]:self.check(s,t,'CARDINAL')
    def test_case(self):
        for s,t in [('Не вистачало 125 учасників','Не вистачало ста двадцяти п’яти учасників'),('Подякували 3 учасникам','Подякували трьом учасникам'),('Зустріли 2 учасників','Зустріли двох учасників'),('На 8 сторінках','На восьми сторінках')]:self.check(s,t,'CARDINAL')
    def test_padding(self):
        self.check('Кількість: 007','Кількість: сім','CARDINAL',meta={'value':'7','original_numeric':'007'})
        self.check('Кількість дорівнює 007','Кількість дорівнює сімом','CARDINAL')
        for s in ('007','Код 007','PIN-код 007'):self.preserve(s)
    def test_decimal_grammar(self):self.check('До 2,5','До двох цілих п’яти десятих','DECIMAL')
    def test_precision(self):
        for loc in LOCALES:
            sep=LOCALES[loc].decimal
            self.check('0'+sep+'00001','нуль цілих одна стотисячна','DECIMAL',loc,{'scale':5,'value':'0.00001'})
            self.check('1'+sep+'000001','одна ціла одна мільйонна','DECIMAL',loc,{'scale':6,'value':'1.000001'})
            self.preserve('0'+sep+'1234567',loc)
            with self.assertRaises(ValueError):parse_number('0'+sep+'00001',LOCALES[loc])
    def test_scale(self):
        self.check('21 тис.','двадцять одна тисяча.','CARDINAL',meta={'exact_quantity':'21000'})
        self.check('1,5 млн','одна ціла п’ять десятих мільйона','DECIMAL',meta={'exact_quantity':'1500000'})
        self.check('2.5M','дві цілих п’ять десятих мільйона','DECIMAL','en-US')
        self.preserve('5m','en-US')
    def test_range(self):
        self.check('5–7','від п’яти до семи','CARDINAL',meta={'quantity_type':'RANGE'})
        self.check('1–2,5 млн','від одного до двох цілих п’яти десятих мільйона','DECIMAL')
        self.check('Від 5–7','Від п’яти до семи','CARDINAL')
        self.check('З 2–4 учасниками','З двома — чотирма учасниками','CARDINAL')
        for s in ('5–2','−5–−2','5-7','Прочитайте цифри 5–7','21–22 книги'):self.preserve(s)
    def test_range_date_collision(self):
        self.check('Значення — 1.5–2.5','Значення — від однієї цілої п’яти десятих до двох цілих п’яти десятих','DECIMAL','en-US')
        for s in ('Дата 1.5–2.5','1.5–2.5'):self.preserve(s,'en-US')
    def test_specialized_classes(self):
        for loc in LOCALES:
            self.check('300 K','триста кельвінів','MEASURE',loc)
            self.check('5–7 кг','від п’яти до семи кілограмів','MEASURE',loc)
            self.check('21 грн','двадцять одна гривня','MONEY',loc)
            self.check('Прочитайте цифри 007','Прочитайте цифри нуль нуль сім','DIGIT',loc)
    def test_unknown_gender_abstention(self):
        for s in ('Надійшло 1 яблуко','1 яблуко','Купили 21 ручку'):self.preserve(s)
    def test_legacy_unchanged(self):
        n=Normalizer()
        self.assertEqual(n.normalize('2 книги').text,'два книги')
        self.assertEqual(n.normalize('5–7').text,'5–7')
        self.assertEqual(n.normalize('0,00001').text,'0,00001')
