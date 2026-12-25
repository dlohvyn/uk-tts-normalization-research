import json
import unittest
from datetime import date
from pathlib import Path
from rule_based import core_normalizer, Normalizer
from rule_based.locales import LOCALES
from rule_based.parsing.date import DateValue, validate_date, MONTHS, WEEKDAYS
from rule_based.verbalization.date import verbalize_date
from rule_based.verbalization.morphology import Case

class DateTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls): cls.ns={l:core_normalizer(l) for l in LOCALES}
    def check(self,s,t,locale='uk-UA',span=None,expected=None):
        r=self.ns[locale].normalize(s);self.assertEqual(r.text,t,s)
        ds=[x for x in r.trace if x.status=='resolved' and (x.rule_id or '').startswith('DATE.')]
        self.assertEqual(len(ds),1,s);d=ds[0];self.assertEqual(d.original,span or s)
        for k,v in (expected or {}).items():self.assertEqual(d.attributes[k],v,(s,k))
        self.assertEqual(s[d.start:d.end],d.original)
        return d
    def preserve(self,s,locale='uk-UA',reason=None):
        r=self.ns[locale].normalize(s);self.assertEqual(r.text,s,s)
        self.assertEqual(len(r.trace),1,s);self.assertEqual(r.trace[0].status,'unresolved',s)
        if reason:self.assertEqual(r.trace[0].reason,reason)
    def test_full_numeric(self):
        t='четверте березня дві тисячі двадцять шостого року'
        for l in LOCALES:
            for s,order in [('04.03.2026','DMY'),('4.3.2026','DMY'),('2026-03-04','YMD'),('3/4/2026' if l=='en-US' else '4/3/2026','MDY' if l=='en-US' else 'DMY')]:
                self.check(s,t,l,expected={'day':4,'month':3,'year':2026,'date_order':order})
    def test_slash_locale(self):
        self.check('03/04/2026','третє квітня дві тисячі двадцять шостого року','en-GB',expected={'date_order':'DMY','day':3,'month':4})
        self.check('03/04/2026','четверте березня дві тисячі двадцять шостого року','en-US',expected={'date_order':'MDY','day':4,'month':3})
    def test_short_year_not_expanded(self):
        t=self.check('04.03.26','четверте березня двадцять шостого року',expected={'year':None,'year_digits':'26','raw_day':'04','raw_month':'03'})
        self.assertEqual(t.attributes['original'],'04.03.26');self.preserve('04.03.00',reason='date_short_year_zero_unresolved')
    def test_invalid_calendar(self):
        for l in LOCALES:
            for s in ('29.02.2025','29.02.1900','31.04.2026','00.03.2026','04.13.2026','0000-03-04','2026-02-30','2026-00-04','00.2026'):
                self.preserve(s,l)
    def test_calendar_validation_grid(self):
        # datetime is a separate stdlib Gregorian API; this is structural validity, not linguistic accuracy.
        for year in (1899,1900,1996,2000,2024,2025,2100,2400):
            for m in range(1,13):
                for d in range(0,33):
                    raw=f'{year:04}-{m:02}-{d:02}';v=DateValue(raw,'FULL_DATE','YMD',day=d,month=m,year=year,year_digits=str(year))
                    try:date(year,m,d);valid=True
                    except ValueError:valid=False
                    if valid:self.assertIs(validate_date(v),v)
                    else:
                        with self.assertRaises(ValueError):validate_date(v)
    def test_partial_and_leap(self):
        self.check('Дата 29.02','Дата двадцять дев’яте лютого',span='29.02',expected={'year':None,'day':29,'month':2})
        self.preserve('Дата 31.04')
        self.check('03.2026','березень дві тисячі двадцять шостого року',expected={'day':None,'date_order':'MY'})
    def test_named_formats(self):
        t='четверте березня дві тисячі двадцять шостого року'
        for s,l in [('4 бер. 2026 р.','uk-UA'),('4 березня 2026 року','uk-UA'),('4th March 2026','en-GB'),('March 4, 2026','en-US'),('Mar 4th, 2026','en-US')]:self.check(s,t+('.' if s.endswith('.') else ''),l)
        self.preserve('11st March 2026','en-GB')
    def test_month_inventory(self):
        self.assertEqual(len(MONTHS),12)
        names=('січня','лютого','березня','квітня','травня','червня','липня','серпня','вересня','жовтня','листопада','грудня')
        for i,name in enumerate(names,1):
            self.check('1 '+name,'перше '+name,expected={'month':i})
    def test_weekday_inventory(self):
        self.assertEqual(len(WEEKDAYS),7)
        for i,(en,uk) in enumerate(zip(('Mon','Tue','Wed','Thu','Fri','Sat','Sun'),('понеділок','вівторок','середа','четвер','п’ятниця','субота','неділя'))):
            self.check(en+', 4 March',uk+', четверте березня','en-GB',expected={'weekday':i})
        self.check('ср, 4.03','середа, четверте березня',expected={'weekday':2})
    def test_day_cases(self):
        self.check('До 4 березня','До четвертого березня',span='4 березня',expected={'case':'genitive'})
        self.check('Перенесли на 4 березня','Перенесли на четверте березня',span='4 березня',expected={'case':'accusative'})
        self.check('Зустріч відбудеться 4 березня','Зустріч відбудеться четвертого березня',span='4 березня')
    def test_year_cases(self):
        self.check('У 2026 році','У дві тисячі двадцять шостому році',span='2026 році')
        self.check('До 2026 року','До дві тисячі двадцять шостого року',span='2026 року')
        self.check('У 2026','У дві тисячі двадцять шостому році',span='2026')
        self.check('У березні 2026 року','У березні дві тисячі двадцять шостого року',span='березні 2026 року')
    def test_calendar_periods(self):
        self.check('XXI століття','двадцять перше століття',expected={'period':21,'date_type':'CENTURY'})
        self.check('у XXI ст.','у двадцять першому столітті.',span='XXI ст.')
        self.check('I тисячоліття','перше тисячоліття')
        self.check('90-ті роки','дев’яності роки',expected={'period':90,'year':None})
        self.check('1990-ті роки','тисяча дев’ятсот дев’яності роки',expected={'period':1990})
        self.preserve('IIII століття')
    def test_academic(self):
        for s in ('2018/2019 навчальний рік','2018/19 навчальний рік'):
            self.check(s,'дві тисячі вісімнадцятий — дві тисячі дев’ятнадцятий навчальний рік',expected={'year':2018,'end_year':2019,'date_type':'ACADEMIC_YEAR'})
        self.preserve('2018/20 навчальний рік')
    def test_shared_range(self):
        self.check('11–15 грудня 2026 року','від одинадцятого до п’ятнадцятого грудня дві тисячі двадцять шостого року',expected={'day':11,'end_day':15,'month':12})
        self.check('від 11–15 грудня','від одинадцятого до п’ятнадцятого грудня',span='11–15 грудня');self.preserve('15–11 грудня')
    def test_ambiguous_and_other_classes(self):
        for s in ('3/4','12/05'):
            self.preserve(s)
        self.check('Дата 12/05','Дата п’яте грудня','en-US',span='12/05')
        for s,l,cls in [('дріб 3/4','uk-UA','FRACTION'),('12.05','en-US','DECIMAL'),('Прочитайте цифри 2026','uk-UA','DIGIT'),('2026 книг','uk-UA','CARDINAL')]:
            r=self.ns[l].normalize(s);self.assertTrue(r.trace[0].rule_id.startswith(cls+'.'));self.assertEqual(r.trace[0].status,'resolved')
    def test_separate_date_time(self):
        for s in ('2026-03-04 14:30','04.03.2026 14:30','4 березня 2026 14:30','4 березня 2026 р. 14:30'):
            r=self.ns['uk-UA'].normalize(s);self.assertEqual(r.text,'четверте березня дві тисячі двадцять шостого року чотирнадцята година тридцять хвилин');self.assertEqual(len(r.trace),2);self.assertEqual(r.trace[1].original,'14:30');self.assertEqual(r.trace[1].status,'resolved')
    def test_deferred_and_machine_shapes(self):
        for s in ('11.12–15.12','28 грудня–5 січня','2020–2026 рр.','XX–XXI століття','2026-03-04T14:30:00Z','2026-W10-3','2026-063'):
            self.preserve(s)
    def test_legacy_default(self):
        self.assertEqual(Normalizer().normalize('04.03.2026').text,'04.03.2026')
    def test_explicit_morphology(self):
        for c,t in zip(Case,('четверте','четвертого','четвертому','четверте','четвертим','четвертому')):
            self.assertEqual(verbalize_date(DateValue('4 березня','DAY_MONTH','DM',day=4,month=3,case=c)),t+' березня')

if __name__=='__main__':unittest.main()
