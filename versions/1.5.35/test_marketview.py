import unittest,os
os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
import gui as g
import marketview as m
import rules as r
from unittest.mock import patch

class MarketTest(unittest.TestCase):
    def setUp(self):
        self.c=r.template(13)
        self.rows=r.history(None,self.c,0,None)[0][-501:]
        self.raw=[dict(zip(('t','o','h','l','c','v'),row)) for row in self.rows]
        self.key=('BTC','3m',14,True)
        self.t=self.rows[-1][0]+12
    def test_indicators(self):
        a=m.prepare(self.raw[::-1],self.key,self.t)
        self.assertEqual(len(a),120)
        for i,x in enumerate(a):
            self.assertEqual(x[:5],self.rows[i-120][:5])
        self.assertAlmostEqual(a[-1][6],list(r.features(self.c,self.rows))[-1][1][1])
        self.assertAlmostEqual(a[-1][5],list(r.features(dict(r.template(0),rsi=14),self.rows))[-1][1][1])
    def test_gap(self):
        with self.assertRaises(ValueError):m.prepare(self.raw[:200]+self.raw[201:],self.key,self.t)
    def test_remaining(self):
        b=dict(watch=True,seen=g.now(),pos=dict(d=-1,qty=2,remain=.5,entry=100.,mark=95.))
        self.assertEqual(g.unreal(b),2.5)
        self.assertFalse(g.delayed(b,True))
        b['seen']-=30
        self.assertTrue(g.delayed(b,True))
        b['closePending']=True
        self.assertFalse(g.holding(b))
    def test_switch(self):
        app=g.QApplication.instance() or g.QApplication([])
        w=m.Market('paper')
        with patch.object(w,'poll',lambda:None):
            w.select(dict(c=self.c));w.accept((self.key,m.prepare(self.raw,self.key,self.t),self.t))
            w.hover=125;w.resize(410,290)
            self.assertFalse(w.grab().isNull())
            w.select(dict(c=dict(self.c,coin='ETH')))
            w.accept((self.key,[1],self.t))
            self.assertFalse(w.data)
    def test_order_and_fill(self):
        b=dict(c=self.c,unit=.0001,leg=dict(wanted='-100',wantedFilled='-6',second='100'))
        self.assertIn('0.0006 / 0.01 BTC',g.execution_text(b))
        self.assertIn('2차 미예약',g.execution_text(b))
        b['leg'].update(wantedFilled='-180',added='80')
        self.assertIn('0.008 / 0.01 BTC',g.execution_text(b))
        b['closePending']=True
        self.assertFalse(g.execution_text(b))
