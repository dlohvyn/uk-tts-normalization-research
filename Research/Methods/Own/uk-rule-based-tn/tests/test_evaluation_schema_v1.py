import copy,unittest
from evaluation.schema_v1 import validate_dataset,preferred_text,compatible_text
from evaluation.metrics_v1 import evaluate

def row():
    return {'id':'r','text':'😀 5 і 7.','spans':[{'start':2,'end':3,'class':'CARDINAL','targets':[{'text':'п’ять'},{'text':'пять'}]}, {'start':6,'end':7,'class':'CARDINAL','targets':[{'text':'сім'}]}]}
def pred(a,b,orig,repl,rule='CARDINAL.basic',status='resolved'):
    return dict(start=a,end=b,original=orig,replacement=repl,rule_id=rule,status=status,reason=None,attributes={})

class SchemaV1Tests(unittest.TestCase):
    def test_offsets_and_alternatives(self):
        r=row();validate_dataset([r]);self.assertEqual(preferred_text(r),'😀 п’ять і сім.')
        self.assertTrue(compatible_text(r,'😀 пять і сім.'));self.assertFalse(compatible_text(r,'😀 п’ять і сім'))
    def test_reject_duplicate_and_invalid(self):
        with self.assertRaises(ValueError):validate_dataset([row(),row()])
        for field,val in [('start',True),('end',20),('class','PLAIN'),('targets',[]),('features',['invented']),('locale','en-CA')]:
            r=row();r['spans'][0][field]=val
            with self.subTest(field=field),self.assertRaises(ValueError):validate_dataset([r])
        r=row();r['spans'][1]['start']=2
        with self.assertRaises(ValueError):validate_dataset([r])
    def test_uniform_span_row_separation(self):
        r=row();o={'text':'😀 п’ять і 7.','trace':[pred(2,3,'5','п’ять'),pred(6,7,'7','7',status='unresolved')]}
        m,d=evaluate([r],[o]);self.assertEqual(m['micro']['span_e2e'],.5);self.assertEqual(m['overall']['joint_success'],0);self.assertEqual(m['micro']['unresolved_overlap'],1)
    def test_correct_text_wrong_class(self):
        r=row();o={'text':preferred_text(r),'trace':[pred(2,3,'5','п’ять','DIGIT.explicit'),pred(6,7,'7','сім')]}
        m,d=evaluate([r],[o]);self.assertEqual(m['overall']['exact_match'],1);self.assertEqual(m['overall']['joint_success'],0);self.assertEqual(m['classes']['DIGIT']['fp'],1)
    def test_extra_unchanged_resolved_span(self):
        r={'id':'negative','text':'A','spans':[]};o={'text':'A','trace':[pred(0,1,'A','A','LETTERS.registry')]}
        m,d=evaluate([r],[o]);self.assertEqual(m['overall']['exact_match'],1);self.assertEqual(m['overall']['preservation_rate'],0);self.assertEqual(m['classes']['LETTERS']['fp'],1)
    def test_semantics_and_text_only(self):
        r=row();o={'text':preferred_text(r),'trace':[pred(2,3,'5','п’ять'),pred(6,7,'7','сім')]}
        m,d=evaluate([r],[o],{'r':{'0':{'value':'5'}}});self.assertEqual(m['micro']['semantic_error'],1);self.assertEqual(m['overall']['exact_match'],1);self.assertEqual(m['overall']['joint_success'],0)
        m,d=evaluate([r],[{'text':o['text']}],trace_available=False);self.assertNotIn('micro',m);self.assertEqual(m['overall']['exact_match'],1)
    def test_bad_trace_reconstruction(self):
        with self.assertRaises(ValueError):evaluate([row()],[{'text':'wrong','trace':[]}])
    def test_undetected_distinct_from_unresolved(self):
        m,d=evaluate([row()],[{'text':row()['text'],'trace':[]}]);self.assertEqual(m['micro']['undetected'],2);self.assertEqual(m['micro']['unresolved_overlap'],0)
