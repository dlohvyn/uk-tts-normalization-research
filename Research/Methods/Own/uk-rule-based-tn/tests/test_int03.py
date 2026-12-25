"""Equivalence properties of exact suffix and structural index optimizations."""
import random, re, unittest
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch
from rule_based import core_normalizer
from rule_based.context.suffix import literal_suffix
from rule_based.patterns import SPACE, alternatives
from rule_based.core import _Containment, _FACTS
from rule_based.rules import date, temporal, core_measure, money
from rule_based.rules.local_context import grammar_cues

class TestINT03(unittest.TestCase):
    def test_suffix_equivalence(self):
        rng=random.Random(42)
        phrases=('о','год:хв','надійшла','код','time','İ','a-b','від')
        for required,sep in ((False,True),(True,False)):
            boundary=r"(?<![\w’'ʼ-])" if required else r'(?<![\w-])'
            pattern=re.compile(boundary+alternatives(phrases)+SPACE+('+' if required else '*')+(r'(?:[:—–-]'+SPACE+'*)?' if sep else '')+r'\Z',re.I)
            for _ in range(4000):
                prefix=rng.choice(['','x','-','_','’','\n','foo ','Дуже ','😃',' '])*rng.randrange(4)
                phrase=rng.choice(phrases+('unknown',''))
                gap=rng.choice(['',' ','\u202f','\u00a0','\n','\t',' '*1000])
                tail=rng.choice(['',':','—','-','–','x'])+rng.choice(['',' ','\u00a0','\t'])
                text=prefix+phrase+gap+tail
                self.assertEqual(bool(pattern.search(text)),literal_suffix(text,phrases,boundary=boundary,required_space=required,separator=sep),repr(text))
    def test_containment_equivalence(self):
        rng=random.Random(17)
        for _ in range(300):
            spans=[(a,a+rng.randrange(1,20)) for a in (rng.randrange(50) for _ in range(30))]
            index=_Containment(spans)
            for _ in range(30):
                a=rng.randrange(60);b=a+rng.randrange(1,25)
                self.assertEqual(index.contains(a,b),any(x<=a and b<=y for x,y in spans))
    def test_request_scope_and_reuse(self):
        n=core_normalizer()
        with patch.object(date,'calendar_spans',wraps=date.calendar_spans) as d,patch.object(temporal,'temporal_spans',wraps=temporal.temporal_spans) as t,patch.object(core_measure,'spans',wraps=core_measure.spans) as m,patch.object(money,'spans',wraps=money.spans) as c:
            for text in ('5 кг; 14:30; 2026 р.','3/4 кг; 25 EUR'):
                n.inspect_candidates(text)
                self.assertIsNone(_FACTS.get())
            self.assertEqual([d.call_count,t.call_count,m.call_count,c.call_count],[2]*4)
    def test_scope_reset_on_error(self):
        n=core_normalizer()
        with patch.object(date,'calendar_spans',side_effect=RuntimeError('probe')):
            with self.assertRaises(RuntimeError):n.inspect_candidates('5 кг')
        self.assertIsNone(_FACTS.get())
    def test_concurrent_normalization(self):
        n=core_normalizer();texts=['Тривалість 2 год 30 хв.','Маса 3/4 кг; 150 грн.','Прочитайте цифри 007','Дата 03.04.2026']*5
        expected=[n.inspect_candidates(x) for x in texts]
        with ThreadPoolExecutor(max_workers=4) as pool:
            self.assertEqual(list(pool.map(n.inspect_candidates,texts)),expected)
