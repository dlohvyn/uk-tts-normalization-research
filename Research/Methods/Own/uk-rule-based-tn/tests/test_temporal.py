import unittest
from rule_based import core_normalizer
from rule_based.locales import LOCALES
from rule_based.parsing.temporal import TimeValue,positional_duration
from rule_based.verbalization.temporal import verbalize_time
from fractions import Fraction

class TemporalTests(unittest.TestCase):
    def check(self,s,expected,cls,span=None,locale='uk-UA'):
        r=core_normalizer(locale).normalize(s); self.assertEqual(r.text,expected,s)
        ts=[t for t in r.trace if t.status=='resolved'];self.assertEqual(len(ts),1,s)
        self.assertTrue(ts[0].rule_id.startswith(cls+'.'));self.assertEqual(ts[0].original,span or s)
        self.assertEqual(s[ts[0].start:ts[0].end],ts[0].original);return ts[0].attributes
    def preserve(self,s,locale='uk-UA'):
        r=core_normalizer(locale).normalize(s);self.assertEqual(r.text,s,s);self.assertFalse(any(t.status=='resolved' for t in r.trace),s)
    def test_clock(self):
        for l in LOCALES:
            a=self.check('14:30','чотирнадцята година тридцять хвилин','TIME',locale=l);self.assertEqual((a['hour'],a['minute'],a['second']),(14,30,None))
            self.check('01:01:01','перша година одна хвилина одна секунда','TIME',locale=l)
            self.check('00:00','нульова година нуль хвилин','TIME',locale=l)
    def test_periods(self):
        for l in LOCALES:
            a=self.check('12:00 AM','дванадцята година ночі нуль хвилин','TIME',locale=l);self.assertEqual(a['resolved_hour_24'],0)
            a=self.check('12:00 PM','дванадцята година дня нуль хвилин','TIME',locale=l);self.assertEqual(a['resolved_hour_24'],12)
            for period in ('PM','p.m.','пп'):
                a=self.check('2:30 '+period,'друга година тридцять хвилин дня'+('.' if period.endswith('.') else ''),'TIME',locale=l);self.assertEqual(a['resolved_hour_24'],14)
    def test_explicit_time(self):
        self.check('14-та година','чотирнадцята година','TIME');self.check('5 год вечора','п’ята година вечора','TIME');self.check('О 14 год 30 хв','О чотирнадцятій годині тридцять хвилин','TIME','14 год 30 хв')
    def test_zeros(self):
        a=self.check('2 PM','друга година дня','TIME');self.assertIsNone(a['minute']);a=self.check('2:00 PM','друга година нуль хвилин дня','TIME');self.assertEqual(a['minute'],0)
    def test_clock_case(self):
        self.check('О 14:30','О чотирнадцятій годині тридцять хвилин','TIME','14:30')
        self.check('До 14:00','До чотирнадцятої години нуля хвилин','TIME','14:00')
    def test_clock_ranges(self):
        a=self.check('2–5 PM','з другої години дня до п’ятої години дня','TIME');self.assertTrue(a['shared_period'])
        self.check('14:30–16:45','з чотирнадцятої години тридцяти хвилин до шістнадцятої години сорока п’яти хвилин','TIME')
    def test_invalid_clock(self):
        for s in ('24:00','23:59:60','25:30','12:75','0:30 PM','13 PM','2:3 PM','14:30 UTC','14:30+02:00','14:30:05.125','PT30M','2:30 AM–5:00','14:30 UTC+02:00','2:30.5 PM','5 S','5 С'):self.preserve(s)
    def test_ambiguous_clock(self):
        for s in ('2:30','Тривалість — 2:30','Тривалість — 25:30'):self.preserve(s)
    def test_duration_units(self):
        for s,o in [('2 год 30 хв','дві години тридцять хвилин'),('1 рік 2 міс.','один рік два місяці.'),('5 с 250 мс','п’ять секунд двісті п’ятдесят мілісекунд'),('2 тиж. 3 дн.','два тижні три дні.'),('2год','дві години'),('90 хв','дев’яносто хвилин')]:self.check(s,o,'DURATION')
    def test_fraction_duration(self):
        for l in LOCALES:
            for s,o in [('½ години','одна друга години'),('2½ години','дві цілих одна друга години'),('3/4 року','три четвертих року')]:self.check(s,o,'DURATION',locale=l)
            s='1,50 год' if l=='uk-UA' else '1.50 h';self.check(s,'одна ціла п’ятдесят сотих години','DURATION',locale=l)
    def test_positional(self):
        self.check('Тривалість (год:хв) — 2:30','Тривалість (год:хв) — дві години тридцять хвилин','DURATION','2:30')
        self.check('Тривалість (хв:с) — 90:15','Тривалість (хв:с) — дев’яносто хвилин п’ятнадцять секунд','DURATION','90:15')
        a=self.check('Тривалість 33:04:59','Тривалість тридцять три години чотири хвилини п’ятдесят дев’ять секунд','DURATION','33:04:59');self.assertEqual(a['total_seconds'],str(33*3600+4*60+59))
    def test_duration_range(self):
        self.check('5–10 хв','від п’яти до десяти хвилин','DURATION');self.check('5 хв–10 хв','від п’яти хвилин до десяти хвилин','DURATION')
        for l in ('en-GB','en-US'):
            self.check('1.5–2.5 h','від однієї цілої п’яти десятих до двох цілих п’яти десятих години','DURATION',locale=l)
            self.preserve('Дата 1.5–2.5 h',l)
    def test_duration_case(self):
        self.check('протягом 2 год 30 хв','протягом двох годин тридцяти хвилин','DURATION','2 год 30 хв');self.check('за 5 хв','за п’ять хвилин','DURATION','5 хв')
    def test_duration_invalid(self):
        for s in ('2 год 75 хв','1 год 2 год','2 хв 1 год','−5 хв','5–2 хв'):self.preserve(s)
    def test_date_conflict(self):
        self.check('2026 р.','дві тисячі двадцять шостий рік.','DATE');self.check('Тривалість 2026 р.','Тривалість дві тисячі двадцять шість років.','DURATION','2026 р.')
    def test_clock_component_matrix(self):
        for hour in range(24):
            for minute in range(60):
                v=TimeValue('',str(hour),f'{minute:02d}');self.assertEqual(v.resolved_hour_24,hour);self.assertEqual(v.minute,minute);self.assertTrue(verbalize_time(v))
        for hour in range(1,13):
            for p in ('AM','PM'):
                for minute in range(60):
                    v=TimeValue('',str(hour),f'{minute:02d}',day_period=p);self.assertEqual(v.resolved_hour_24,hour%12+12*(p=='PM'));self.assertTrue(verbalize_time(v))
    def test_duration_exact_totals(self):
        for h in (0,1,2,25,90):
            for m in range(60):
                for s in (0,1,59):
                    v=positional_duration(f'{h}:{m:02d}:{s:02d}','HMS');self.assertEqual(v.total_seconds,Fraction(h*3600+m*60+s))
    def test_compact(self):
        self.assertEqual(verbalize_time(TimeValue('09:05','09','05'),variant='COMPACT'),'дев’ята нуль п’ять')
        self.assertEqual(verbalize_time(TimeValue('07:00','07','00'),variant='COMPACT'),'сьома рівно')
