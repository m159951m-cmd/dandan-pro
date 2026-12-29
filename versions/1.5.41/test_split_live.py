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
        # Restore a v1.5.24 leg to test the legacy IOC recovery path.
        original=Broker.resolve_entry
        def legacy(h,l,*args):
            l.pop('reserveMode',None)
            l['second']=str(2500-abs(D(l['wanted']))) if d==1 else str(2499-abs(D(l['wanted'])))
            return original(h,l,*args)
        with patch.object(Broker,'resolve_entry',legacy):h=self.enter(d)
        l=self.b['leg']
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
    def recovery(self,d,after=False,crsi=False):
        h,l=self.begin(d,'none' if after else 'full')
        name='long' if d>0 else 'short'
        at=l['addAt'];old=list(l['ids']);p=self.api.p[name]
        if crsi:
            h.track_tp(l,cancel=True)
            self.b['c'].update(kind=13)
        def fake(path,method='GET',body=None,**kw):
            r=self.api(path,method,body,**kw)
            if (not after and path=='/accounts') or (after and method=='POST' and path=='/orders' and body.get('tif')=='ioc'):
                p['mark_price']=l['entry']
            return r
        h.api=fake;h.monitor()
        self.assertEqual(l['addAt'],at);self.assertEqual(l['ids'],old)
        self.assertTrue(h.has_stop(name,h.pending()))
        self.assertEqual(bool(l.get('take')),not crsi)
        self.assertNotIn('adding',l);self.assertNotIn('cause',self.b)
        self.assertEqual(self.api.adds,int(after))
        h=Broker(self.w,self.b);h.monitor()
        self.assertEqual(self.api.adds,int(after))
        self.api.mode='full';p['mark_price']=at
        h.monitor();h.monitor()
        self.assertEqual(self.api.adds,int(after)+1)
        self.assertNotIn('addAt',l);self.assertTrue(h.has_stop(name,h.pending()))
    def test_rebound_long(self):self.recovery(1)
    def test_rebound_short(self):self.recovery(-1)
    def test_rebound_crsi(self):self.recovery(1,False,True)
    def test_zero_rebound_long(self):self.recovery(1,True)
    def test_zero_rebound_short(self):self.recovery(-1,True)
