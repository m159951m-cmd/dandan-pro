import test_pro,unittest
from unittest.mock import patch
from core import Broker,D,now
class Exchange(test_pro.Venue):
    mode='full';adds=0
    def __call__(self,path,method='GET',body=None,**kwargs):
        if path=='/orders' and method=='POST' and body.get('tif')=='ioc' and not body.get('reduce_only'):
            self.adds+=1
            n=D(body['size']);p=self.p['long' if n>0 else 'short']
            old=D(p['size']);q=n if self.mode!='partial' else n//2
            if self.mode=='none':q=D(0)
            if self.mode=='race':old=D(0);self.orders.clear()
            p.update(size=str(old+q),entry_price=str((old*D(p['entry_price'])+q*D(body['price']))/(old+q)))
            r=dict(body,id='12345',status='finished',left=str(n-q))
            self.normal['12345']=r
            if self.mode=='timeout':raise TimeoutError()
            return r
        return super().__call__(path,method,body,**kwargs)
class Cases(unittest.TestCase):
    setUp=test_pro.Tests.setUp
    enter=test_pro.Tests.enter
    def begin(self,d=1,mode='full'):
        self.api=self.w.api=Exchange();self.api.mode=mode
        self.c['splitEntry']=True;self.b['c']['splitEntry']=True
        h=self.enter(d);l=self.b['leg']
        self.api.p['long' if d>0 else 'short']['mark_price']=l['addAt']
        return h,l
    def test_long(self):
        h,l=self.begin();self.assertEqual(D(l['n']),1250)
        h.monitor();self.assertEqual(D(l['n']),2500);self.assertEqual(D(l['entry']),D('99.8'))
        self.assertTrue(h.has_stop('long',h.pending()));h.monitor();self.assertEqual(self.api.adds,1)
    def test_short(self):
        h,l=self.begin(-1);h.monitor();self.assertLess(D(l['n']),-1250);self.assertTrue(h.has_stop('short',h.pending()))
    def test_partial(self):
        h,l=self.begin(mode='partial');h.monitor();self.assertEqual(D(l['n']),1875);self.assertTrue(h.has_stop('long',h.pending()))
    def test_lost(self):
        h,l=self.begin(mode='timeout')
        with self.assertRaises(TimeoutError):h.monitor()
        Broker(self.w,self.b).monitor();self.assertEqual(self.api.adds,1);self.assertNotIn('adding',l)
    def test_cancel(self):
        h,l=self.begin();self.b['run']=False
        with patch('bot.time.sleep'):h.monitor()
        self.assertEqual(self.api.adds,0);self.assertEqual(self.api.p['long']['size'],'0')
    def test_none(self):
        h,l=self.begin(mode='none')
        with patch('bot.time.sleep'):h.monitor()
        self.assertEqual(self.api.p['long']['size'],'0')
    def test_race(self):
        h,l=self.begin(mode='race')
        with patch('bot.time.sleep'),self.assertRaises(RuntimeError):h.monitor()
        self.assertEqual(self.api.p['long']['size'],'0');self.assertFalse(self.b['run'])
