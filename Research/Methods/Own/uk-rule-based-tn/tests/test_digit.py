import unittest
from rule_based import core_normalizer
from rule_based.locales import LOCALES
from rule_based.parsing.digit import parse_digit
from rule_based.verbalization.digit import verbalize_digit, reading_groups
from rule_based.parsing.numeric import parse_number
from rule_based.verbalization.decimal import verbalize_decimal

class DigitTests(unittest.TestCase):
    def test_exact_structure(self):
        for locale in LOCALES.values():
            v=parse_digit('00\u00a012\u202f005',locale)
            self.assertEqual(v.digits,'0012005')
            self.assertEqual(v.input_groups,('00','12','005'))
            self.assertEqual(v.separators,('\u00a0','\u202f'))
            self.assertEqual(v.attributes()['leading_zero_count'],2)
            self.assertEqual(v.attributes()['digit_count'],7)
        self.assertEqual(parse_digit('000').attributes()['leading_zero_count'],3)

    def test_invalid_formats(self):
        for s in ('',' 1','1 ','+123','1.2','1,2','1-2','1/2','１２','١٢','¹²','1\t2','1\n2'):
            with self.subTest(s=s),self.assertRaises(ValueError): parse_digit(s)

    def test_default(self):
        self.assertEqual(verbalize_digit(parse_digit('001234')),'нуль нуль один два три чотири')
        self.assertEqual(verbalize_digit(parse_digit('000')),'нуль нуль нуль')

    def test_preserve_input(self):
        self.assertEqual(verbalize_digit(parse_digit('12 345'),mode='GROUPED_DIGITS',grouping_strategy='PRESERVE_INPUT'),'дванадцять триста сорок п’ять')
        self.assertEqual(verbalize_digit(parse_digit('015 000 105'),mode='GROUPED_DIGITS',grouping_strategy='PRESERVE_INPUT'),'нуль п’ятнадцять нуль нуль нуль сто п’ять')
        with self.assertRaises(ValueError): verbalize_digit(parse_digit('1234'),mode='GROUPED_DIGITS',grouping_strategy='PRESERVE_INPUT')

    def test_fixed_direction(self):
        v=parse_digit('12345')
        for size,direction,expected in [(2,'LEFT_TO_RIGHT',('12','34','5')),(2,'RIGHT_TO_LEFT',('1','23','45')),(3,'LEFT_TO_RIGHT',('123','45')),(3,'RIGHT_TO_LEFT',('12','345'))]:
            self.assertEqual(reading_groups(v,mode='GROUPED_DIGITS',grouping_strategy='FIXED_SIZE',group_size=size,grouping_direction=direction),expected)

    def test_custom(self):
        v=parse_digit('123456')
        self.assertEqual(verbalize_digit(v,mode='GROUPED_DIGITS',grouping_strategy='CUSTOM',custom_groups=['1','23','456']),'один двадцять три чотириста п’ятдесят шість')
        for groups in (['12','345'],['012','345','6'],['1234','56'],['12','34','65']):
            with self.assertRaises(ValueError): reading_groups(v,mode='GROUPED_DIGITS',grouping_strategy='CUSTOM',custom_groups=groups)

    def test_explicit_policy(self):
        v=parse_digit('123')
        for opts in ({'mode':'GROUPED_DIGITS'},{'mode':'GROUPED_DIGITS','grouping_strategy':'FIXED_SIZE','group_size':4},{'group_size':2},{'mode':'unknown'},{'mode':'GROUPED_DIGITS','grouping_strategy':'PRESERVE_INPUT','group_size':2}):
            with self.assertRaises(ValueError): reading_groups(v,**opts)

    def test_exhaustive_group_invariants(self):
        for i in range(1000):
            s=f'{i:03d}';v=parse_digit(s)
            for size in (1,2,3):
                for direction in ('LEFT_TO_RIGHT','RIGHT_TO_LEFT'):
                    opts=dict(mode='GROUPED_DIGITS',grouping_strategy='FIXED_SIZE',group_size=size,grouping_direction=direction)
                    g=reading_groups(v,**opts)
                    self.assertEqual(''.join(g),s)
                    self.assertTrue(all(1<=len(x)<=size for x in g))
                    self.assertTrue(verbalize_digit(v,**opts))

    def test_core_offsets_and_context(self):
        for l in LOCALES:
            s='🙂 Прочитайте цифри 0 0 7; маса 5 кг.'
            r=core_normalizer(l).normalize(s)
            self.assertEqual(r.text,'🙂 Прочитайте цифри нуль нуль сім; маса п’ять кілограмів.')
            self.assertEqual([t.original for t in r.trace],['0 0 7','5 кг'])
            self.assertEqual(r.trace[0].rule_id,'DIGIT.explicit_sequence')
            self.assertEqual(r.trace[0].attributes['digits'],'007')
            for t in r.trace:self.assertEqual(s[t.start:t.end],t.original)

    def test_extension_precedence(self):
        for s in ('PIN-код 007','Код 125','Телефон +380 67 123 45 67','Номер замовлення 123456'):
            r=core_normalizer().normalize(s)
            self.assertEqual(r.text,s)
            self.assertEqual(r.trace[0].reason,'deferred_digit_extension')

    def test_no_digit_by_shape(self):
        n=core_normalizer()
        for s in ('125 книг','007','5 кг','0,007','5-й поверх','дріб 6/8','Прочитайте цифри 1-2'):
            self.assertFalse(any(t.status=='resolved' and (t.rule_id or '').startswith('DIGIT.') for t in n.normalize(s).trace))

    def test_decimal_shared_reader(self):
        v=parse_number('1,0050',LOCALES['uk-UA'])
        self.assertEqual(verbalize_decimal(v,mode='SEPARATOR_BASED'),'один кома нуль нуль п’ять нуль')

if __name__=='__main__': unittest.main()
