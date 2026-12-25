"""Selection-specific tests: controlled overlaps, policy and exhaustive oracle."""
import unittest
from dataclasses import dataclass
from itertools import combinations
import random
from rule_based import Normalizer, RuleRegistry, SelectionConfig, SelectionStrategy
from rule_based.rules import DEFAULT_REGISTRY
from rule_based.execution.selection_strategies import weighted_interval
from test_candidate_execution import rule


@dataclass(frozen=True)
class Interval:
    start: int
    end: int
    index: int
    weight: int
    @property
    def rule_order(self): return self.index
    @property
    def rule(self):
        from types import SimpleNamespace as NS
        return NS(spec=NS(priority=self.weight))


def disjoint(items):
    return all(a.end <= b.start or b.end <= a.start for a,b in combinations(items,2))


class SelectionTests(unittest.TestCase):
    def setup_overlap(self):
        return RuleRegistry((rule('SYMBOL.middle',r'\?\+', 'A',90),
                             rule('SYMBOL.left',r'!\?', 'B',60),
                             rule('SYMBOL.right',r'\+#', 'C',60)))

    def inspect(self, strategy, registry=None, text='!?+#', protect=False, **kwargs):
        return Normalizer(strategy='candidate', registry=registry, protect_envelopes=protect,
                          selection=SelectionConfig(strategy, **kwargs)).inspect_candidates(text)

    def test_global_beats_greedy(self):
        registry=self.setup_overlap()
        a=self.inspect('greedy_priority',registry)
        b=self.inspect('weighted_interval',registry)
        self.assertEqual(a.result.text,'!A#')
        self.assertEqual(b.result.text,'BC')
        self.assertEqual(sum(d.priority for d in b.decisions if d.disposition=='selected'),120)

    def test_longest_distinct(self):
        registry=RuleRegistry((rule('SYMBOL.short',r'\?', 'A',90),rule('SYMBOL.long',r'!\?\+', 'B',10)))
        self.assertEqual(self.inspect('greedy_priority',registry).result.text,'!A+#')
        self.assertEqual(self.inspect('longest_match',registry).result.text,'B#')

    def test_specificity_independent(self):
        registry=self.setup_overlap()
        report=self.inspect('specificity',registry,specificity={'SYMBOL.left':9,'SYMBOL.right':8})
        self.assertEqual(report.result.text,'BC')

    def test_weight_override(self):
        self.assertEqual(self.inspect('weighted_interval',self.setup_overlap(),weights={'SYMBOL.middle':150}).result.text,'!A#')

    def test_negative_and_zero_weight(self):
        r=self.inspect('weighted_interval',self.setup_overlap(),weights={k:0 for k in ('SYMBOL.middle','SYMBOL.left','SYMBOL.right')})
        self.assertEqual(r.result.text,'!?+#')
        self.assertTrue(all(d.reason=='not_selected_by_objective' for d in r.decisions))

    def test_weighted_tie(self):
        registry=self.setup_overlap()
        r=self.inspect('weighted_interval',registry,weights={'SYMBOL.middle':120})
        self.assertEqual(r.result.text,'!A#')
        self.assertEqual(r,self.inspect('weighted_interval',registry,weights={'SYMBOL.middle':120}))

    def test_fragmentation_risk_and_protection(self):
        for strategy in SelectionStrategy:
            r=self.inspect(strategy,text='1,50 кг',protect=True,weights={'CARDINAL.basic':10000,'MEASURE.simple_quantity':1})
            self.assertEqual(r.result.text,'одна ціла п’ятдесят сотих кілограма')
        r=self.inspect('weighted_interval',text='1,50 кг',weights={'CARDINAL.basic':10000,'MEASURE.simple_quantity':1})
        self.assertEqual(r.result.text,'один,п’ятдесят кг')

    def test_guards_are_common(self):
        for strategy in SelectionStrategy:
            for raw in ('5 м²','31.02.2026','5–7 кг','12/05'):
                r=self.inspect(strategy,text=raw,protect=True)
                self.assertEqual(r.result.text,raw)
                self.assertEqual(r.result.trace[0].status,'unresolved')

    def test_inventory_invariant_and_blockers(self):
        inventory=None
        for strategy in SelectionStrategy:
            r=self.inspect(strategy,self.setup_overlap())
            current=[(d.index,d.start,d.end,d.rule_id) for d in r.decisions]
            if inventory is None: inventory=current
            self.assertEqual(current,inventory)
            for d in r.decisions:
                if d.reason=='overlap':
                    other=r.decisions[d.conflicts_with]
                    self.assertEqual(other.disposition,'selected')
                    self.assertTrue(d.start<other.end and other.start<d.end)

    def test_no_fallback_after_realization_error(self):
        registry=DEFAULT_REGISTRY.with_rule(rule('CARDINAL.invalid','42','',500,True))
        for strategy in SelectionStrategy:
            r=self.inspect(strategy,registry,text='42',specificity={'CARDINAL.invalid':9})
            self.assertEqual(r.result.text,'42')
            self.assertEqual(r.result.trace[0].reason,'probe_rejected')

    def test_config_validation_and_snapshot(self):
        weights={'SYMBOL.middle':120}
        c=SelectionConfig('weighted_interval',weights=weights)
        weights['SYMBOL.middle']=1
        self.assertEqual(c.weights['SYMBOL.middle'],120)
        with self.assertRaises(TypeError): c.weights['SYMBOL.middle']=1
        with self.assertRaises(ValueError): SelectionConfig('unknown')
        with self.assertRaises(ValueError): SelectionConfig(weights={'a':True})
        with self.assertRaises(ValueError): Normalizer(selection=c)

    def test_weighted_exhaustive_oracle(self):
        rng=random.Random(704)
        for _ in range(500):
            items=[]
            for i in range(rng.randrange(1,10)):
                a=rng.randrange(0,12); b=rng.randrange(a+1,15)
                items.append(Interval(a,b,i,rng.randrange(-5,16)))
            picked=weighted_interval(items,lambda c:c.weight)
            oracle=max(sum(c.weight for c in sub) for k in range(len(items)+1)
                       for sub in combinations(items,k) if disjoint(sub))
            self.assertTrue(disjoint(picked))
            self.assertEqual(sum(c.weight for c in picked),oracle)
            self.assertEqual(picked,weighted_interval(list(reversed(items)),lambda c:c.weight))

    def test_empty_weighted(self):
        self.assertEqual(weighted_interval([],lambda c:1),())
