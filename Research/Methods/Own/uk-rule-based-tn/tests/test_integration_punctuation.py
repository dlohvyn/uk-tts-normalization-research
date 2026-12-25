import unittest
from rule_based import core_normalizer
from rule_based.punctuation import sentence_boundary, preserve_consumed_dot

class IntegrationPunctuationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.n=core_normalizer()
    def check(self,source,expected):
        result=self.n.normalize(source);self.assertEqual(result.text,expected)
        parts=[];cursor=0
        for t in result.trace:
            self.assertLessEqual(cursor,t.start);self.assertEqual(source[t.start:t.end],t.original)
            parts.extend((source[cursor:t.start],t.replacement));cursor=t.end
        self.assertEqual(''.join(parts)+source[cursor:],expected)
        return result
    def test_audit_s06(self):
        r=self.check('Зустріч о 14:30; тривалість 2 год 30 хв.','Зустріч о чотирнадцятій годині тридцять хвилин; тривалість дві години тридцять хвилин.')
        self.assertEqual(r.trace[-1].original,'2 год 30 хв.');self.assertTrue(r.trace[-1].replacement.endswith('.'))
    def test_following_sentence_and_line(self):
        for gap in (' Далі.','\nДалі.','\nдалі.'):
            self.check('50 коп.'+gap,'п’ятдесят копійок.'+gap)
    def test_nonterminal(self):
        self.check('50 коп. і 5 грн.','п’ятдесят копійок і п’ять гривень.')
        self.check('50 коп., потім.','п’ятдесят копійок, потім.')
        self.check('50 коп.!','п’ятдесят копійок!')
    def test_quotes_whitespace(self):
        self.check('«50 коп.»  ','«п’ятдесят копійок.»  ')
        self.check('«50 коп.», потім.','«п’ятдесят копійок», потім.')
    def test_graphic_abbreviation_line_boundary(self):
        self.check('і т. д.\nдалі текст.','і так далі.\nдалі текст.')
        self.check('і т. д.\nДалі текст.','і так далі.\nДалі текст.')
        self.check('проф.\nІваненко','професор\nІваненко')
    def test_dotless_and_literal_symbol(self):
        r=self.check('Маса 5 кг.','Маса п’ять кілограмів.');self.assertEqual(r.trace[0].original,'5 кг')
        self.check('Символ: «.»','Символ: «крапка»')
        self.check('Символ №.','Символ номер.')
        self.check('Символ §§.','Символ параграфи.')
    def test_initials_and_unresolved(self):
        self.check('Т. Г. Шевченко','те ге Шевченко')
        self.check('Тривалість 1/0 год.','Тривалість 1/0 год.')
        self.check('Він — тут.','Він — тут.')
    def test_policy_compatibility(self):
        n=core_normalizer(punctuation_policy='legacy')
        self.assertEqual(n.normalize('2 год 30 хв.').text,'дві години тридцять хвилин')
        with self.assertRaises(ValueError):core_normalizer(punctuation_policy='unknown')
    def test_idempotent_terminal_dot(self):
        self.assertEqual(preserve_consumed_dot('50 коп.',7,'50 коп.','п’ятдесят копійок.','MONEY.simple'),'п’ятдесят копійок.')
        self.assertFalse(sentence_boundary(', потім.'))
