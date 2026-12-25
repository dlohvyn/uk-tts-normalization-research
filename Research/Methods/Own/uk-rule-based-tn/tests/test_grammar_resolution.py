import unittest
from types import SimpleNamespace
from dataclasses import replace
from rule_based import (Normalizer, GrammarConfig, GrammarCue, LexiconAnalyzer,
                        PymorphyAnalyzer, GuardConfig, DisambiguationConfig, SelectionConfig)
from rule_based.context import ContextView, NounAnalysis
from rule_based.verbalization.morphology import Case
from rule_based.rules.cardinal import RULE
from rule_based.parsing.numeric import parse_number
from rule_based.locales import LOCALES


def norm(**kw):
    return Normalizer(strategy='candidate',guards=GuardConfig(),grammar=GrammarConfig(),**kw)

class GrammarResolutionTests(unittest.TestCase):
    def assert_reading(self,source,expected,case=None):
        r=norm().inspect_candidates(source)
        self.assertEqual(r.result.text,expected)
        self.assertEqual(len(r.grammar_resolutions),1)
        g=r.grammar_resolutions[0]
        self.assertEqual(source[g.start:g.end],g.original)
        if case: self.assertEqual(g.selected.case,case)
        return g

    def test_feminine_neuter_and_masculine(self):
        self.assert_reading('Надійшла 21 заявка','Надійшла двадцять одна заявка',Case.NOM)
        self.assert_reading('1 вікно','одне вікно')
        self.assert_reading('21 стіл','двадцять один стіл')

    def test_genitive(self):
        self.assert_reading('Не вистачало 125 учасників','Не вистачало ста двадцяти п’яти учасників',Case.GEN)
        self.assert_reading('до 25 учасників','до двадцяти п’яти учасників',Case.GEN)

    def test_dative(self):
        self.assert_reading('Подякували 3 учасникам','Подякували трьом учасникам',Case.DAT)
        self.assert_reading('допомогти 5 студентам','допомогти п’ятьом студентам',Case.DAT)

    def test_accusative_animate(self):
        g=self.assert_reading('Зустріли 2 учасників','Зустріли двох учасників',Case.ACC)
        self.assertTrue(g.selected.animate)

    def test_accusative_inanimate(self):
        g=self.assert_reading('Придбали 125 книг','Придбали сто двадцять п’ять книг',Case.ACC)
        self.assertFalse(g.selected.animate)

    def test_ambiguous_preposition_noun_resolves(self):
        self.assert_reading('з 25 учасниками','з двадцятьма п’ятьма учасниками',Case.INS)
        self.assert_reading('на 5 сторінках','на п’яти сторінках',Case.LOC)

    def test_noun_case_not_numeral_case(self):
        g=self.assert_reading('5 учасників','5 учасників')
        self.assertEqual({h.case for h in g.hypotheses},{Case.NOM,Case.GEN,Case.ACC})
        self.assertEqual(g.reason,'ambiguous_grammatical_realization')

    def test_consensus_no_fabricated_case(self):
        g=self.assert_reading('2 книги','дві книги')
        self.assertIsNone(g.selected)
        self.assertEqual(g.reason,'realization_consensus')
        self.assertEqual({h.case for h in g.hypotheses},{Case.NOM,Case.ACC})

    def test_measure_case_and_precision(self):
        self.assert_reading('До 5 кг','До п’яти кілограмів',Case.GEN)
        self.assert_reading('до 2,50 м','до двох цілих п’ятдесяти сотих метра',Case.GEN)

    def test_measure_ambiguous(self):
        g=self.assert_reading('з 5 кг','з 5 кг')
        self.assertEqual({h.case for h in g.hypotheses},{Case.GEN,Case.INS})
        self.assertIsNone(g.replacement)

    def test_unknown_noun(self):
        g=self.assert_reading('до 1 невідомого','до 1 невідомого')
        self.assertEqual(g.analyses,())
        g=self.assert_reading('до 5 невідомих','до п’яти невідомих')
        self.assertEqual(g.reason,'realization_consensus')
        self.assertIsNone(g.selected)

    def test_contradictory_noun(self):
        g=self.assert_reading('до 2 книги','до 2 книги')
        self.assertEqual(g.reason,'incompatible_noun_agreement')

    def test_isolated_default(self):
        g=self.assert_reading('125','сто двадцять п’ять',Case.NOM)
        self.assertEqual(g.cues,('isolated_default',))

    def test_conflicting_cues(self):
        cfg=GrammarConfig(cues=(GrammarCue('g',('до',),(Case.GEN,)),GrammarCue('d',('до',),(Case.DAT,))))
        r=Normalizer(strategy='candidate',grammar=cfg).inspect_candidates('до 5 кг')
        self.assertEqual(r.result.text,'до 5 кг')
        self.assertEqual(r.grammar_resolutions[0].reason,'conflicting_government')

    def test_no_cross_sentence_or_cropped_cue(self):
        for text,window in [('до. 5',64),('до\n5',64),('псевдодо 5',3)]:
            with self.subTest(text=text):
                r=Normalizer(strategy='candidate',grammar=GrammarConfig(window=window)).inspect_candidates(text)
                self.assertEqual(r.grammar_resolutions[0].cues,())
                self.assertEqual(r.result.text,text)

    def test_cropped_right_word_not_a_noun(self):
        r=Normalizer(strategy='candidate',grammar=GrammarConfig(window=6)).inspect_candidates('21 книгаподібна')
        self.assertEqual(r.grammar_resolutions[0].analyses,())
        self.assertEqual(r.result.text,'21 книгаподібна')

    def test_combined_classification_and_grammar(self):
        n=norm(disambiguation=DisambiguationConfig())
        r=n.inspect_candidates('Не вистачало 125 учасників')
        self.assertEqual(r.classifications[0].selected_class,'CARDINAL')
        self.assertEqual(r.result.text,'Не вистачало ста двадцяти п’яти учасників')
        r=n.inspect_candidates('Прочитайте цифри 125')
        self.assertEqual(r.classifications[0].selected_class,'DIGIT')
        self.assertEqual(r.grammar_resolutions,())
        self.assertEqual(r.result.text,'Прочитайте цифри 125')

    def test_classification_abstention_is_not_overridden(self):
        r=norm(disambiguation=DisambiguationConfig()).inspect_candidates('Подякували 3 учасникам')
        self.assertIsNone(r.classifications[0].selected_class)
        self.assertEqual(r.grammar_resolutions,())
        self.assertEqual(r.result.text,'Подякували 3 учасникам')

    def test_money_not_implemented(self):
        r=norm().inspect_candidates('Зі 125 грн')
        self.assertEqual(r.result.text,'Зі 125 грн')
        self.assertEqual(r.grammar_resolutions,())

    def test_all_selectors_and_input_locales(self):
        for selector in ('greedy_priority','longest_match','specificity','weighted_interval'):
            for loc in LOCALES:
                r=norm(locale=loc,selection=SelectionConfig(selector)).normalize('До 5 кг')
                self.assertEqual(r.text,'До п’яти кілограмів')

    def test_opt_in_and_validation(self):
        with self.assertRaises(ValueError): Normalizer(grammar=GrammarConfig())
        with self.assertRaises(TypeError): Normalizer(strategy='candidate',grammar=True)
        self.assertEqual(Normalizer(strategy='candidate').normalize('Не вистачало 125 учасників').text,'Не вистачало сто двадцять п’ять учасників')

    def test_unknown_renderer_output_is_not_silently_accepted(self):
        bad=replace(RULE,contextual_render=lambda v,g:None)
        with self.assertRaises(TypeError): GrammarConfig().resolve(ContextView('5',0,1,'uk-UA'),bad,parse_number('5',LOCALES['uk-UA']))

    def test_adapter_preserves_syncretism_and_plural_gender(self):
        def parse(pos,case,known=True,gender=None):
            return SimpleNamespace(is_known=known,normal_form='книга',tag=SimpleNamespace(POS=pos,case=case,number='plur',gender=gender,animacy='inan'),normalized=SimpleNamespace(tag=SimpleNamespace(gender='femn')))
        fake=SimpleNamespace(parse=lambda w:[parse('NOUN','nomn'),parse('NOUN','accs'),parse('NOUN','gent',False),parse('VERB','nomn')])
        analyses=PymorphyAnalyzer(fake).analyze('Книги')
        self.assertEqual({(a.case,a.gender,a.animate) for a in analyses},{(Case.NOM,'f',False),(Case.ACC,'f',False)})

    def test_lexicon_retains_ambiguous_forms(self):
        a=LexiconAnalyzer().analyze('книги')
        self.assertEqual({(x.number,x.case) for x in a},{('singular',Case.GEN),('plural',Case.NOM),('plural',Case.ACC)})

    def test_offsets_external_noun_untouched(self):
        s='Не вистачало 125 учасників; до 5 кг.'
        r=norm().inspect_candidates(s)
        self.assertEqual(r.result.text,'Не вистачало ста двадцяти п’яти учасників; до п’яти кілограмів.')
        self.assertEqual([t.original for t in r.result.trace],['125','5 кг'])
        self.assertEqual([s[t.start:t.end] for t in r.result.trace],['125','5 кг'])

