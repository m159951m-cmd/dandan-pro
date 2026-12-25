import unittest
from rules import *
import test_pro
from core import Broker
class Box(unittest.TestCase):
    setUp=test_pro.Tests.setUp
    def test_anchor(self):
        for k in (6,7,8):
            c=template(k);rows,t=history(None,c,0,None)
            signals=[(i,z) for i,z in features(c,rows) if z[0]]
            self.assertTrue(signals)
            for i,z in signals:
                self.assertEqual(z,list(features(c,rows[:i+1]))[-1][1])
                lv=patrick.levels(c,z,z[3])
                if lv:
                    self.assertGreater(z[0]*(z[3]-lv[0]),0)
                    self.assertGreater(z[0]*(lv[1]-z[3]),0)
                    if k==7:self.assertAlmostEqual(abs(lv[1]-z[3]),3*abs(z[3]-lv[0]))
    def test_orders(self):
        self.b['c']=template(7)
        h=Broker(self.w,self.b)
        h.open((1,50,100,100,'box',[50],[99,103]),now(),50,self.api.m)
        self.assertEqual(float(self.b['leg']['sl']),99)
        self.assertEqual(float(self.b['leg']['take']['price']),103)
    def test_delta(self):
        stats=[dict(time=50,long_taker_size=100,short_taker_size=80)]
        self.assertTrue(patrick.delta_ok({},stats,50,1))
        self.assertFalse(patrick.delta_ok({},stats,50,-1))
        self.assertFalse(patrick.delta_ok({},stats,40,1))
    def test_flat(self):
        for k in (6,7,8):
            self.assertFalse(patrick.setup(template(k),[(i*900,100,101,99,100,10) for i in range(101)],100)[0])
