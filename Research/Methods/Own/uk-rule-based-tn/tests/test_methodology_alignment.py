"""Candidate regression fixtures from methodology.zip, not independent gold."""
import unittest
from rule_based import Normalizer
from rule_based.locales import LOCALES
from rule_based.parsing.numeric import parse_number, ParseError
from rule_based.resources import load_units


class MethodologyAlignment(unittest.TestCase):
    def setUp(self):
        self.n = Normalizer()

    def test_trillion_magnitude(self):
        for raw, expected in [('1000000000000', 'один трильйон'),
                              ('2\u00a0000\u00a0000\u00a0000\u00a0005', 'два трильйони п’ять'),
                              ('5000000000000', 'п’ять трильйонів')]:
            with self.subTest(raw=raw):
                self.assertEqual(self.n.normalize(raw).text, expected)
        with self.assertRaisesRegex(ParseError, 'integer_out_of_scope'):
            parse_number('1000000000000000', LOCALES['uk-UA'])

    def assert_deferred(self, raw, n=None):
        r = (n or self.n).normalize(raw)
        self.assertEqual(r.text, raw)
        self.assertEqual(len(r.trace), 1)
        self.assertEqual(r.trace[0].status, 'unresolved')
        self.assertEqual(r.trace[0].original, raw)
        self.assertIsNone(r.trace[0].rule_id)

    def test_temporal_not_measure(self):
        self.assertEqual(load_units()['с'].category, 'temporal')
        for raw in ['22 с','2 год 30 хв','1 хв 25 с','5 с 250 мс','2 роки']:
            with self.subTest(raw=raw): self.assert_deferred(raw)

    def test_compound_protection(self):
        for raw in ['1 м 25 см','5 кг–7 кг','5–7 кг','5–10 м²','90 км/год','5 кВт⋅год','5 кг/м³','2½ м','½ л','3/4 л','5 м²','150 грн/кг']:
            with self.subTest(raw=raw): self.assert_deferred(raw)

    def test_scaled_numbers_deferred(self):
        for raw in ['1 трлн','5–7 млн','1,5 млн','1,5 тис.','1250 тис.']:
            with self.subTest(raw=raw): self.assert_deferred(raw)

    def test_currency_and_full_unit_names(self):
        for raw in ['USD 150','£1,250.50','150 грн 25 коп.','150 кілограмів','5 ТБ']:
            with self.subTest(raw=raw): self.assert_deferred(raw)

    def test_compact_scale_unit_ambiguity(self):
        self.assert_deferred('5m', Normalizer('en-GB'))
        self.assertEqual(Normalizer('en-GB').normalize('5m').trace[0].reason, 'ambiguous_scale_or_unit')
        self.assertEqual(Normalizer('en-GB').normalize('5 m').text, 'п’ять метрів')

    def test_precision_and_original_notation(self):
        raw = '−1\u202f250,0500'
        v = parse_number(raw, LOCALES['uk-UA'])
        self.assertEqual(v.attributes()['original_numeric'],raw)
        self.assertEqual(v.attributes()['decimal_separator'],',')
        self.assertEqual(v.canonical,'-1250.0500')
        self.assertEqual(v.scale,4)

    def test_relative_and_temperature(self):
        for raw, expected in [('5‰','п’ять проміле'),('−5 °C','мінус п’ять градусів Цельсія'),('−0,00 °C','мінус нуль цілих нуль сотих градуса Цельсія'),('90°','дев’яносто градусів')]:
            with self.subTest(raw=raw):
                self.assertEqual(self.n.normalize(raw).text,expected)

    def test_extension_scope(self):
        self.assertEqual(self.n.normalize('5 мВт').trace[0].attributes['unit_coverage'],'extension_candidate')
        self.assertEqual(self.n.normalize('5 МВт').trace[0].attributes['unit_coverage'],'core_candidate')

    def test_independent_quantities_not_merged(self):
        text = '🙂 5 кг, 7 кг.'
        r = self.n.normalize(text)
        self.assertEqual(r.text,'🙂 п’ять кілограмів, сім кілограмів.')
        self.assertEqual(len(r.trace),2)
        for trace in r.trace:
            self.assertEqual(text[trace.start:trace.end],trace.original)
