import unittest
from fractions import Fraction
from rule_based import core_normalizer,Normalizer
from rule_based.locales import LOCALES
from rule_based.rules.money import REG
from rule_based.resources import load_units,ROOT

class MoneyMeasureTests(unittest.TestCase):
 def check(self,s,out,cls,loc='uk-UA',sem=None):
  r=core_normalizer(loc).normalize(s);self.assertEqual(r.text,out,s)
  self.assertEqual(len(r.trace),1,s);t=r.trace[0];self.assertEqual(t.status,'resolved');self.assertEqual(t.rule_id.split('.')[0],cls);self.assertEqual(s[t.start:t.end],t.original)
  for k,v in (sem or {}).items():self.assertEqual(t.attributes[k],v,s)
  return t
 def preserve(self,s,loc='uk-UA'):
  r=core_normalizer(loc).normalize(s);self.assertEqual(r.text,s);self.assertFalse(any(t.status=='resolved' for t in r.trace));self.assertTrue(r.trace,s)
 def test_currencies(self):
  self.assertEqual(set(REG),{'UAH','USD','EUR','GBP','PLN','JPY','KWD'})
  for s,v,code in [('1 грн','одна гривня','UAH'),('US$1','один долар США','USD'),('1 EUR','один євро','EUR'),('1 GBP','один фунт стерлінгів','GBP'),('1 PLN','один злотий','PLN'),('1 JPY','одна єна','JPY'),('1 KWD','один кувейтський динар','KWD')]:self.check(s,v,'MONEY',sem={'currency_code':code,'semantic_value':'1'})
 def test_currency_ambiguity(self):
  self.check('$150','сто п’ятдесят доларів','MONEY',sem={'currency_code':None,'semantic_value':None});self.preserve('5 ¥');self.preserve('5 p');self.preserve('5 gr')
 def test_precision(self):
  for s,sp,scale in [('1,5 грн','одна ціла п’ять десятих гривні',1),('1,50 грн','одна гривня п’ятдесят копійок',2),('1,500 грн','одна ціла п’ятсот тисячних гривні',3)]:self.check(s,sp,'MONEY',sem={'input_fraction_digits':scale,'semantic_value':'3/2'})
 def test_major_minor(self):
  for s,sp,sem in [('0,05 грн','нуль гривень п’ять копійок','1/20'),('−0,00 грн','мінус нуль гривень нуль копійок','0'),('1,125 KWD','один кувейтський динар сто двадцять п’ять філсів','9/8'),('150,25 JPY','сто п’ятдесят цілих двадцять п’ять сотих єни','601/4')]:self.check(s,sp,'MONEY',sem={'semantic_value':sem})
 def test_composite(self):
  self.check('−150 грн 25 коп.','мінус сто п’ятдесят гривень двадцять п’ять копійок.','MONEY',sem={'semantic_value':'-601/4'});t=self.check('150 грн 00 коп.','сто п’ятдесят гривень нуль копійок.','MONEY',sem={'semantic_value':'150'});self.assertEqual(t.attributes['components'][1]['original_numeric'],'00');self.check('150 USD 25 cents','сто п’ятдесят доларів США двадцять п’ять центів','MONEY','en-US')
 def test_money_signs(self):
  for s in ('−$150','$-150','-$150'):self.check(s,'мінус сто п’ятдесят доларів','MONEY')
 def test_scale(self):
  self.check('½ млн грн','одна друга мільйона гривень','MONEY',sem={'semantic_value':'500000'});self.check('$2.5M','дві цілих п’ять десятих мільйона доларів','MONEY','en-US');self.check('½ млн т','одна друга мільйона тонн','MEASURE',sem={'exact_quantity':'500000'})
 def test_range(self):
  for s,sp,cls in [('100–150 грн','від ста до ста п’ятдесяти гривень','MONEY'),('$100–150','від ста до ста п’ятдесяти доларів','MONEY'),('5–7 кг','від п’яти до семи кілограмів','MEASURE'),('5 кг–7 кг','від п’яти кілограмів до семи кілограмів','MEASURE'),('½–¾ л','від однієї другої до трьох четвертих літра','MEASURE')]:self.check(s,sp,cls)
 def test_distinct_currencies(self):
  r=core_normalizer().normalize('100 USD–150 EUR');self.assertEqual(r.text,'сто доларів США–сто п’ятдесят євро');self.assertEqual([t.original for t in r.trace],['100 USD','150 EUR']);self.assertEqual([t.attributes['currency_code'] for t in r.trace],['USD','EUR'])
 def test_measure_registry(self):
  for s,sp,u in [('90 км/год','дев’яносто кілометрів за годину','kilometer_per_hour'),('5 м²','п’ять квадратних метрів','square_meter'),('1 кВт·год','одна кіловат-година','kilowatt_hour'),('22 т','двадцять дві тонни','tonne'),('5 kW','п’ять кіловатів','kilowatt'),('5 kg','п’ять кілограмів','kilogram')]:self.check(s,sp,'MEASURE','en-US',{'unit':u})
 def test_measure_composite(self):
  for s,sp in [('1 м 25 см','один метр двадцять п’ять сантиметрів'),('2 км 500 м','два кілометри п’ятсот метрів'),('2 кг 500 г','два кілограми п’ятсот грамів'),('1 л 250 мл','один літр двісті п’ятдесят мілілітрів'),('5 ft 10 in','п’ять футів десять дюймів')]:self.check(s,sp,'MEASURE',sem={'quantity_type':'COMPOSITE'})
 def test_measure_fraction_and_context(self):
  self.check('3/4 кг','три четвертих кілограма','MEASURE',sem={'exact_quantity':'3/4'});self.check('до 5 кг','до п’яти кілограмів','MEASURE');self.check('007 кг','сім кілограмів','MEASURE',sem={'original_numeric':'007'});self.preserve('з 5 кг')
 def test_protection(self):
  for s in ('150 грн/кг','1/0 грн','150 грн 125 коп.','150 грн −25 коп.','150,25 грн 10 коп.','5 кг²','1/0 кг','1 м 125 см','25 см 1 м','5 кг/м³','500 г–2 кг','−15–−5 °C','5S','($150)'):self.preserve(s)
 def test_exact_money_matrix(self):
  n=core_normalizer();count=0
  for integer in (0,1,2,21,100,150):
   for cents in range(100):
    s=f'{integer},{cents:02} грн';r=n.normalize(s);t=r.trace[0];self.assertEqual(t.status,'resolved',s);self.assertEqual(Fraction(t.attributes['semantic_value']),Fraction(integer*100+cents,100));self.assertEqual(t.attributes['input_fraction_digits'],2);count+=1
  self.assertEqual(count,600)
 def test_legacy_unchanged(self):
  for s in ('150 грн','3/4 кг','5 м²'):self.assertEqual(Normalizer().normalize(s).text,s)
