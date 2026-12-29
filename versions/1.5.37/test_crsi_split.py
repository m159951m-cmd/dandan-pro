import unittest
from unittest.mock import patch
from rules import template,simulate
from core import valid,now,key,D
import test_split_live as split
class Both(unittest.TestCase):
    setUp=split.Cases.setUp
    enter=split.Cases.enter
    begin=split.Cases.begin
    def run_side(self,d):
        self.b['c']=self.c=dict(template(13),splitEntry=True)
        valid(self.c)
        t=now();self.w.cache[(key(self.b),'3m',t//180*180)]=(t,[])
        with patch('core.now',return_value=t),patch('core.crsi_series',return_value=[(101,10 if d==1 else 90)]):
            h,l=self.begin(d)
        first=abs(D(l['n']));second=D(l['second']);self.assertIn(second-first,(0,1));self.assertNotIn('take',l)
        h.monitor()
        self.assertEqual(abs(D(l['n'])),first+second)
        self.assertEqual(self.b['pos']['entry'],float(l['entry']))
        self.assertNotIn('take',l);self.assertNotIn('addAt',l)
        self.assertTrue(h.has_stop('long' if d==1 else 'short',h.pending()))
        h.monitor();self.assertEqual(self.api.adds,1)
    def test_long(self):self.run_side(1)
    def test_short(self):self.run_side(-1)
    def test_backtest(self):
        c=dict(template(13),splitEntry=True,sl=1,hold=3)
        rows=[(j*180,100,100,99,100,10) for j in range(4)]
        with patch('rules.features',return_value=[(j,(1,20,100,100,'test',[])) for j in range(3)]):
            r=simulate(c,rows,0,slip=0)[0]
        self.assertAlmostEqual(r['qty'],1.25+125/99);self.assertAlmostEqual(r['entry'],250/r['qty']);self.assertEqual(r['exit'],'시간 종료')
