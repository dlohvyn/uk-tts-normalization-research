"""Pure cache tests; no grammar or model loads."""
from dataclasses import dataclass
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from opt03a_probe_cache import ProbeCache


@dataclass(frozen=True)
class Span:
    start:int
    end:int
    surface:str


@dataclass(frozen=True)
class Hypothesis:
    span:Span
    candidates:tuple


class CacheTests(unittest.TestCase):
    def setUp(self):
        self.calls=[]
        def probe(text,start,end,kinds,**kw):
            self.calls.append((text[start:end],tuple(kinds),kw))
            if text[start:end]=="!":
                raise ValueError("probe")
            if text[start:end]=="?":
                return ()
            return (Hypothesis(Span(start,end,text[start:end]),("a","b")),)
        self.cache=ProbeCache(probe,2)
        self.kw=dict(profile="strict",cache_dir=".cache",format_locale="uk-UA",max_candidates=32)

    def call(self,text,start,end,kinds=("cardinal",),**kw):
        return self.cache(text,start,end,kinds,**(self.kw|kw))

    def test_rebase(self):
        a=self.call("12",0,2)
        b=self.call("abc 12",4,6)
        self.assertEqual(b[0].span,Span(4,6,"12"))
        self.assertEqual(a[0].span,Span(0,2,"12"))
        self.assertEqual(a[0].candidates,b[0].candidates)
        self.assertEqual(len(self.calls),1)

    def test_key_isolation(self):
        self.cache.capacity=16
        self.call("12",0,2)
        self.call("12",0,2,format_locale="en-GB")
        self.call("12",0,2,max_candidates=8)
        self.call("12",0,2,profile="expand")
        self.call("12",0,2,cache_dir=".other")
        self.call("12",0,2,("digit","cardinal"))
        self.call("12",0,2,("cardinal","digit"))
        self.assertEqual(len(self.calls),7)

    def test_empty_result(self):
        self.assertEqual(self.call("?",0,1),())
        self.assertEqual(self.call("x?",1,2),())
        self.assertEqual(self.cache.hits,1)

    def test_error_not_cached(self):
        for _ in range(2):
            with self.assertRaisesRegex(ValueError,"probe"):
                self.call("!",0,1)
        self.assertEqual(len(self.calls),2)
        self.assertEqual(self.cache.failures,2)
        self.assertEqual(len(self.cache.entries),0)

    def test_lru(self):
        self.call("1",0,1)
        self.call("2",0,1)
        self.call("1",0,1)
        self.call("3",0,1)
        self.call("2",0,1)
        self.assertEqual(self.cache.hits,1)
        self.assertEqual(self.cache.evictions,2)

    def test_disabled_and_reset(self):
        self.cache.capacity=0
        self.call("1",0,1)
        self.call("1",0,1)
        self.assertEqual(len(self.calls),2)
        self.cache.capacity=2
        self.call("1",0,1)
        self.cache.clear_entries()
        self.call("1",0,1)
        self.assertEqual(len(self.calls),4)

if __name__=="__main__":
    unittest.main()
