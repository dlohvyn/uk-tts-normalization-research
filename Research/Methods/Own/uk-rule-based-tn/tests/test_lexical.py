import json
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory
import unittest
from rule_based import core_normalizer, Normalizer
from rule_based.resources import ROOT
from rule_based.rules.lexical import LexicalRegistry, LexicalRules, UK, EN

class LexicalTests(unittest.TestCase):
    def setUp(self): self.n=core_normalizer()
    def check(self,source,expected,spans=None,n=None):
        r=(n or self.n).normalize(source)
        self.assertEqual(r.text,expected,source)
        cursor=0;parts=[]
        for t in r.trace:
            self.assertLessEqual(cursor,t.start);self.assertEqual(source[t.start:t.end],t.original)
            parts.extend([source[cursor:t.start],t.replacement]);cursor=t.end
        self.assertEqual(''.join(parts)+source[cursor:],expected)
        if spans is not None:
            self.assertEqual([(t.original,t.rule_id.split('.')[0],t.attributes.get('reading_mode') if t.rule_id.split('.')[0] in ('ABBREVIATION','LETTERS') else None) for t in r.trace if t.status=='resolved'],spans)
        return r
    def test_abbreviation_context(self):
        for source,expected in [('Київська обл.','Київська область.'),('у Київській обл.,','у Київській області,'),('обл. центр','обласний центр')]:
            with self.subTest(source=source):self.check(source,expected,[('обл.','ABBREVIATION','EXPAND')])
    def test_dotted_and_dotless(self):
        self.check('грн.','гривня.',[('грн','ABBREVIATION','EXPAND')]);self.check('коп.','копійка.',[('коп.','ABBREVIATION','EXPAND')])
        self.assertTrue(self.n.normalize('коп.').trace[0].attributes['sentence_dot'])
        self.assertFalse(self.n.normalize('і т. д.,').trace[0].attributes['sentence_dot'])
    def test_multi_component_boundaries(self):
        for sp in (' ','\u00a0','\u202f','  '):self.check('і т.'+sp+'д.','і так далі.',[('т.'+sp+'д.','ABBREVIATION','EXPAND')])
        self.check('та ін.','та інші.',[('ін.','ABBREVIATION','EXPAND')])
        self.check('в. о. директора','виконувач обов’язків директора',[('в. о.','ABBREVIATION','EXPAND')])
    def test_hyphen_slash(self):
        self.check('вид-во','видавництво',[('вид-во','ABBREVIATION','EXPAND')]);self.check('а/с','абонентська скринька',[('а/с','ABBREVIATION','EXPAND')])
    def test_personal_initials(self):
        self.check('Т. Г. Шевченко','те ге Шевченко',[('Т.','ABBREVIATION','SPELL_LETTERS'),('Г.','ABBREVIATION','SPELL_LETTERS')])
        self.check('А. Потім він пішов.','А. Потім він пішов.',[])
    def test_letter_sequences(self):
        self.check('Літери А Б В','Літери а бе ве',[('А Б В','LETTERS','SPELL_LETTERS')])
        self.check('Літери А, Б, В','Літери а, бе, ве',[(x,'LETTERS','SPELL_LETTERS') for x in 'АБВ'])
        self.check('Літери А і Б','Літери а і бе',[(x,'LETTERS','SPELL_LETTERS') for x in 'АБ'])
    def test_alphabet_inventory(self):
        lex=LexicalRules()
        self.assertEqual(set(lex.registry.alphabets['uk']),set(UK));self.assertEqual(set(lex.registry.alphabets['en-GB']),set(EN))
        for lang,letters in [('uk',UK),('en',EN)]:
            for c in letters:
                with self.subTest(lang=lang,letter=c):
                    r=self.n.normalize('Літера '+c);self.assertEqual(r.trace[0].original,c);self.assertEqual(r.trace[0].attributes['language'],lang);self.assertEqual(r.trace[0].replacement,lex.spell(c,lang))
    def test_independent_reading_locale(self):
        for loc in ('uk-UA','en-GB','en-US'):
            self.check('Літера Z','Літера зед',n=core_normalizer(loc,latin_names='en-GB'))
            self.check('Літера Z','Літера зі',n=core_normalizer(loc,latin_names='en-US'))
    def test_read_as_word_is_not_keep(self):
        self.check('НАТО','НАТО',[('НАТО','LETTERS','READ_AS_WORD')]);self.check('ЦУМі','ЦУМі',[('ЦУМі','LETTERS','READ_AS_WORD')])
        r=self.check('НАТО','НАТО',[],n=core_normalizer(initialism_mode='KEEP'));self.assertEqual(r.trace[0].status,'unresolved')
        self.check('ЗСУ','Збройні Сили України',[('ЗСУ','LETTERS','EXPAND')],n=core_normalizer(initialism_mode='EXPAND'))
        r=self.check('До ЗСУ','До ЗСУ',[],n=core_normalizer(initialism_mode='EXPAND'));self.assertEqual(r.trace[0].status,'unresolved')
    def test_mixed_names_and_compounds(self):
        self.check('USB та HDMI','ю ес бі та ейч ді ем ай',[(x,'LETTERS','SPELL_LETTERS') for x in ('USB','HDMI')]);self.check('H&M','ейч енд ем',[('H&M','LETTERS','SPELL_LETTERS')]);self.check('PIN-код','пі ай ен-код',[('PIN','LETTERS','SPELL_LETTERS')]);self.check('Т-подібний','те-подібний',[('Т','LETTERS','SPELL_LETTERS')])
    def test_precedence(self):
        for source,expected,cls in [('5 кг','п’ять кілограмів','MEASURE'),('50 коп.','п’ятдесят копійок.','MONEY'),('100 USD','сто доларів США','MONEY'),('X століття','десяте століття','DATE'),('2 год','дві години','DURATION'),('5 млн','п’ять мільйонів','CARDINAL')]:
            with self.subTest(source=source):self.check(source,expected,[(source,cls,None)])
    def test_deferred_and_plain(self):
        for s in ('PIN-код 007','USB-123','Ан-225','IT','обл.','ст.','А і Б','сільрада','натовець','Літери АB','Тривалість (год:хв)','fooUSBbar'):
            with self.subTest(source=s):self.check(s,s,[])
        self.assertEqual(Normalizer().normalize('USB').trace,())
    def test_external_registry_and_duplicates(self):
        with TemporaryDirectory() as temp:
            d=Path(temp)
            for name in ('alphabet_names.json','abbreviations.json','initialisms.json'):shutil.copy(ROOT/name,d/name)
            p=d/'abbreviations.json';rows=json.loads(p.read_text());new=dict(id='test_entry',aliases=['умов.'],language='uk',source='test only',title=False,readings=[{'output':'умовний'}]);rows.append(new);p.write_text(json.dumps(rows,ensure_ascii=False))
            self.check('умов. знак','умовний знак',[('умов.','ABBREVIATION','EXPAND')],n=core_normalizer(lexical_directory=d))
            self.check('умов. знак','умов. знак',[])
            rows.append({**new,'id':'duplicate'});p.write_text(json.dumps(rows,ensure_ascii=False))
            with self.assertRaises(ValueError):LexicalRegistry(d)
