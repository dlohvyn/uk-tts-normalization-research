import json
from pathlib import Path
import tempfile
import unittest
from rule_based import core_normalizer, CORE_REGISTRY
from rule_based.rule_contracts import CORE_CLASSES
from rule_based.rules.symbol import SymbolRules

class SymbolTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.n=core_normalizer()
    def resolved(self,s):return [(t.original,t.rule_id.split('.')[0],t.replacement) for t in self.n.normalize(s).trace if t.status=='resolved']
    def test_all_core_classes(self):self.assertEqual({r.semiotic_class for r in CORE_REGISTRY.rules},CORE_CLASSES)
    def test_named_and_punctuation(self):
        self.assertEqual(self.resolved('Символ: «:»'),[(':','SYMBOL','двокрапка')])
        for s in ('Привіт!','Так?','Він — тут.','Привіт, світе.','слово*','...','*','/'):
            with self.subTest(s=s):self.assertEqual(self.n.normalize(s).text,s);self.assertEqual(self.resolved(s),[])
    def test_standalone(self):
        for s,out in [('₴','гривня'),('±','плюс-мінус'),('§§','параграфи'),('©','авторське право'),('¥','знак єни або юаня')]:
            with self.subTest(s=s):self.assertEqual(self.resolved(s),[(s,'SYMBOL',out)])
    def test_currency_not_inferred(self):
        for s in ('$','£','¥'):self.assertIsNone(self.n.normalize(s).trace[0].attributes['currency_code'])
    def test_reference_spans(self):
        self.assertEqual(self.resolved('№ 5'),[('№','SYMBOL','номер'),('5','CARDINAL','п’ять')])
        self.assertEqual(self.resolved('відповідно до § 62'),[('§','SYMBOL','параграфа'),('62','CARDINAL','шістдесят два')])
        t=self.n.normalize('§§ 61–62').trace[0];self.assertEqual(t.attributes['components'],['§','§']);self.assertEqual((t.start,t.end),(0,2))
        self.assertEqual(self.resolved('¶ 3'),[('¶','SYMBOL','знак абзацу'),('3','CARDINAL','три')])
    def test_conjunction(self):
        self.assertEqual(self.n.normalize('кава & чай').text,'кава і чай');self.assertEqual(self.resolved('А & Б'),[])
    def test_specialized_priority(self):
        for s,c in [('25%','MEASURE'),('150 ₴','MONEY'),('−125','CARDINAL'),('14:30','TIME'),('H&M','LETTERS'),('а/с','ABBREVIATION')]:
            with self.subTest(s=s):self.assertEqual([x[1] for x in self.resolved(s)],[c])
    def test_extension_protection(self):
        for s in ('№5','§62','©2026','§§§ 61','name123@example.com','https://example.com/123','#123','@user123','5 = 7','5=7','5 ± 7','x = 5','x + 5','5^2','5 > 7','5 × 7','5 ¥'):
            with self.subTest(s=s):r=self.n.normalize(s);self.assertEqual(r.text,s);self.assertFalse(self.resolved(s))
    def test_keep(self):
        n=core_normalizer(symbol_mode='KEEP');r=n.normalize('§');self.assertEqual(r.text,'§');self.assertEqual(r.trace[0].status,'unresolved');self.assertEqual(r.trace[0].reason,'symbol_keep_pronunciation_unspecified')
        self.assertEqual(n.normalize('25%').text,'двадцять п’ять відсотків')
    def test_external_registry(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'symbols.json';p.write_text(json.dumps([{'symbol':'♠','group':'custom','name':'піки'}]),encoding='utf8')
            n=core_normalizer(symbols_path=p);self.assertEqual(n.normalize('♠').text,'піки');self.assertEqual(n.normalize('25%').text,'двадцять п’ять відсотків')
            p.write_text(json.dumps([{'symbol':'♠','group':'custom','name':'піки'}]*2),encoding='utf8')
            with self.assertRaises(ValueError):SymbolRules(p)
    def test_invalid_reading_mode(self):
        with self.assertRaises(ValueError):core_normalizer(symbol_mode='UNKNOWN')
