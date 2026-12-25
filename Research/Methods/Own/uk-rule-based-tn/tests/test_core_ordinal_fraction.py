import unittest
import re
from rule_based import Normalizer, core_normalizer, CORE_REGISTRY
from rule_based.locales import LOCALES
from rule_based.fraction_patterns import FRACTIONS, simple_fraction_pattern
from rule_based.parsing.fraction import parse_fraction
from rule_based.verbalization.fraction import verbalize_fraction
from rule_based.rules import DEFAULT_REGISTRY


class CoreIntegrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ns={locale:core_normalizer(locale) for locale in LOCALES}

    def check(self, source, target, locale='uk-UA', kind=None, span=None):
        r=self.ns[locale].normalize(source)
        self.assertEqual(r.text,target,source)
        cursor=0; parts=[]
        for t in r.trace:
            self.assertLessEqual(cursor,t.start)
            self.assertEqual(source[t.start:t.end],t.original)
            parts.extend([source[cursor:t.start],t.replacement]); cursor=t.end
        parts.append(source[cursor:]); self.assertEqual(''.join(parts),r.text)
        if kind:
            self.assertEqual(len(r.trace),1,source)
            self.assertEqual(r.trace[0].status,'resolved')
            self.assertTrue(r.trace[0].rule_id.startswith(kind+'.'))
            if span is not None: self.assertEqual(r.trace[0].original,span)
        return r

    def preserved(self,source,locale='uk-UA'):
        r=self.check(source,source,locale)
        self.assertEqual(len(r.trace),1,source)
        self.assertEqual(r.trace[0].original,source)
        self.assertEqual(r.trace[0].status,'unresolved')
        return r.trace[0]

    def test_core_registry(self):
        self.assertEqual(len(CORE_REGISTRY.rules),41)
        self.assertEqual({x.semiotic_class for x in CORE_REGISTRY.rules},{'CARDINAL','DECIMAL','MEASURE','ORDINAL','FRACTION','DIGIT','DATE','TIME','DURATION','MONEY','ABBREVIATION','LETTERS','SYMBOL'})
        self.assertEqual(len(DEFAULT_REGISTRY.rules),3)
        self.assertEqual(Normalizer().normalize('5-й поверх').text,'5-й поверх')

    def test_uk_ordinal(self):
        for source,target in [('5-й поверх','п’ятий поверх'),('1-ша сторінка','перша сторінка'),('2-га заявка','друга заявка'),('5-та сторінка','п’ята сторінка'),('23-тє місце','двадцять третє місце'),('5-ті місця','п’яті місця'),('3-й','третій'),('200-й','двохсотий'),('2001-й','дві тисячі перший'),('125-й студент','сто двадцять п’ятий студент')]:
            with self.subTest(source=source): self.check(source,target,kind='ORDINAL',span=source.split()[0])

    def test_grouped_ordinals(self):
        for sep in (' ','\u00a0','\u202f'):
            self.check('1'+sep+'250-й','тисяча двісті п’ятдесятий',kind='ORDINAL')

    def test_english_ordinals(self):
        for locale in ('en-GB','en-US'):
            for source,target in [('1st','перший'),('2nd','другий'),('3rd','третій'),('4th','четвертий'),('11th','одинадцятий'),('12th','дванадцятий'),('13th','тринадцятий'),('21st','двадцять перший'),('111th','сто одинадцятий'),('112th','сто дванадцятий'),('113th','сто тринадцятий'),('1,250th','тисяча двісті п’ятдесятий')]:
                self.check(source,target,locale,'ORDINAL')

    def test_invalid_suffixes(self):
        for x in ('11st','12nd','13rd','21th'):
            self.assertEqual(self.preserved(x,'en-US').reason,'ordinal_invalid_english_suffix')
        for x in ('5-ша','3-ге'):
            self.assertEqual(self.preserved(x).reason,'ordinal_suffix_context_conflict')
        self.preserved('0-й'); self.preserved('-5-й'); self.preserved('21st')

    def test_ordinal_grammar(self):
        for s,t in [('на 36-му кілометрі','на тридцять шостому кілометрі'),('до 125-го учасника','до сто двадцять п’ятого учасника'),('бачу 5-го учасника','бачу п’ятого учасника'),('на 5-й сторінці','на п’ятій сторінці'),('на 23-му місці','на двадцять третьому місці')]:
            self.check(s,t,kind='ORDINAL')
        self.check('від 5-го до 7-го розділу','від п’ятого до сьомого розділу')

    def test_ordinal_unresolved_context(self):
        for s in ('5-й невідомий','5-го сторінка','на 5-та сторінка'):
            r=self.check(s,s); self.assertEqual(r.trace[0].status,'unresolved')

    def test_scales(self):
        for s,t in [('3-тисячний учасник','трьохтисячний учасник'),('35-мільйонний','тридцятип’ятимільйонний'),('4-мільярдний','чотирьохмільярдний')]:
            self.check(s,t,kind='ORDINAL')

    def test_roman_and_page(self):
        self.check('у XXI розділі','у двадцять першому розділі',kind='ORDINAL',span='XXI')
        self.check('IV розділ','четвертий розділ',kind='ORDINAL',span='IV')
        self.check('120 сторінка','сто двадцята сторінка',kind='ORDINAL',span='120')
        self.check('на 120 сторінці','на сто двадцятій сторінці',kind='ORDINAL',span='120')
        for s in ('IIII розділ','1 сторінка'):
            self.assertEqual(self.check(s,s).trace[0].status,'unresolved')
        self.check('IV','IV')

    def test_deferred_calendar(self):
        # DATE owns these spans now; ensure no partial ORDINAL normalization.
        for s,t in [('XXI століття','двадцять перше століття'),('I тисячоліття','перше тисячоліття'),('90-ті роки','дев’яності роки'),('2026-й рік','дві тисячі двадцять шостий рік'),('5-те січня','п’яте січня')]:
            self.check(s,t,kind='DATE',span=s)
        for s in ('4th March 2026','March 4th, 2026'):
            self.check(s,'четверте березня дві тисячі двадцять шостого року','en-US','DATE',s)

    def test_deferred_ranges(self):
        for s in ('5-й–7-й','5–7-й','XVI–XVIII','½–¾','1/4–3/4'):
            self.preserved(s)

    def test_fraction_explicit_context(self):
        for locale in LOCALES:
            for s,t in [('дріб 1/2','дріб одна друга'),('3/4 частини','три четвертих частини'),('дріб 6/8','дріб шість восьмих'),('дріб 21/2','дріб двадцять одна друга'),('дріб 5/5','дріб п’ять п’ятих'),('дріб 7/4','дріб сім четвертих'),('0/5','нуль п’ятих')]:
                self.check(s,t,locale,'FRACTION')

    def test_unicode_forms(self):
        for l in LOCALES:
            for s in ('3⁄4','¾','³⁄₄'):
                self.check(s,'три четвертих',l,'FRACTION')
            for s in ('2 1/2','2\u00a01/2','2\u202f1⁄2','2\u20601⁄2','2½','2 ½','2¹⁄₂','2\u2060¹⁄₂'):
                self.check(s,'дві цілих одна друга',l,'FRACTION')
            for symbol in FRACTIONS['vulgar_fractions']:
                v=parse_fraction(symbol,LOCALES[l]); r=self.check(symbol,verbalize_fraction(v),l,'FRACTION')
                self.assertEqual(r.trace[0].attributes['semantic_value'],str(v.exact))

    def test_fraction_sign_and_structure(self):
        for s,t in [('−2½','мінус дві цілих одна друга'),('+3⁄4','плюс три четвертих'),('−0/5','мінус нуль п’ятих'),('6⁄8','шість восьмих')]:
            r=self.check(s,t,kind='FRACTION'); self.assertEqual(r.trace[0].attributes['original_numeric'],s)
        self.assertEqual(self.ns['uk-UA'].normalize('6⁄8').trace[0].attributes['semantic_value'],'3/4')

    def test_fraction_grammar(self):
        self.check('до ½','до однієї другої',kind='FRACTION')
        r=self.check('з ½','з ½'); self.assertEqual(r.trace[0].reason,'fraction_ambiguous_grammar')

    def test_fraction_ambiguity(self):
        for l in LOCALES:
            for s in ('1/2','12/05','1/2026','3/4','1/0','2 5/4','3/4abc','1/abc'):
                self.preserved(s,l)
            for s in ('Код 3/4','Дата 3⁄4'):
                r=self.check(s,s,l); self.assertEqual(r.trace[0].reason,'fraction_nonfraction_context')
            day='четверте березня' if l=='en-US' else 'третє квітня'
            self.check('Дата 3/4','Дата '+day,l,'DATE','3/4')
            self.check('3/4/2026',day+' дві тисячі двадцять шостого року',l,'DATE')

    def test_deferred_composites(self):
        for l in LOCALES:
            for s in ('3/4 млн','½–¾ млн','1/2 кг 5 г'):
                self.preserved(s,l)

    def test_mixed_text_and_offsets(self):
        r=self.check('🙂 до 125-го учасника; дріб 6/8; маса 5 кг.', '🙂 до сто двадцять п’ятого учасника; дріб шість восьмих; маса п’ять кілограмів.')
        self.assertEqual([t.original for t in r.trace],['125-го','6/8','5 кг'])
        self.assertEqual([t.rule_id.split('.')[0] for t in r.trace],['ORDINAL','FRACTION','MEASURE'])
        self.check('5-й поверх; ½ кг; маса 5 кг.','п’ятий поверх; одна друга кілограма; маса п’ять кілограмів.')

    def test_shared_fraction_pattern(self):
        pat=re.compile(simple_fraction_pattern())
        for n in range(20):
            for d in range(1,20):
                for sign in ('','+','−'):
                    for slash in ('/','⁄'):
                        s=f'{sign}{n}{slash}{d}'
                        self.assertIsNotNone(pat.fullmatch(s))
                        self.assertEqual(parse_fraction(s,LOCALES['uk-UA']).original,s)

if __name__=='__main__': unittest.main()
