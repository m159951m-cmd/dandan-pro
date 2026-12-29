import unittest
from unittest.mock import patch
from core import Broker,D,now,positions,rounded,size,ClosePending
import test_pro

class Reservations(unittest.TestCase):
    setUp=test_pro.Tests.setUp
    def setup_order(self,d=1):
        self.c.update(cap=100,lev=10,splitEntry=True,compound=False)
        self.b['c']=self.c
        for p in self.api.p.values():p['leverage']='10'
        h=Broker(self.w,self.b)
        h.open((d,22,100,100,'',[22]),now(),100,self.api.m)
        return h,self.b['leg']
    def opened(self,d=1):
        h,l=self.setup_order(d)
        a=self.api.normal[l['rest']['id']]
        self.assertEqual(a['tif'],'gtc')
        self.assertEqual(a['status'],'open')
        self.assertFalse(a['reduce_only'])
        self.assertGreater((D(a['price'])-D(l['sl']))*d,0)
        for o in (a,self.api.normal['1']):
            cost=abs(D(o['size']))*D(o['price'])*D('.001')
            self.assertTrue(0<=500-cost<D(o['price'])*D('.001'))
        h.audit(positions(self.api,h.contract),h.pending())
        return h,l,a
    def fill(self,d,partial=False):
        h,l,a=self.opened(d)
        s='long' if d==1 else 'short'
        p=self.api.p[s];n=D(l['n']);q=D(a['size'])
        if partial:q=q//3
        a.update(left=str(D(a['size'])-q),status='open' if partial else 'finished')
        e=(D(l['entry'])*n+D(a['price'])*q)/(n+q)
        p.update(entry_price=str(e),size=str(n+q),mark_price=a['price'])
        h.monitor()
        self.assertEqual(D(l['n']),n+q)
        self.assertEqual(l['sl'],rounded(e*(1-d*h.stop),D(l['tick']),d>0))
        self.assertTrue(h.has_stop(s,h.pending()))
        self.assertNotIn('rest',l);self.assertEqual(a['status'],'finished')
        self.assertEqual(len(self.api.orders),1)
        self.assertEqual(D(self.api.normal[l['take']['id']]['size']),-n-q)
        h.monitor();self.assertEqual(len([r for r in self.api.normal.values() if r['tif']=='gtc']),1)
    def test_long(self):self.fill(1)
    def test_short(self):self.fill(-1)
    def test_partial(self):self.fill(1,True)
    def test_partial_short(self):self.fill(-1,True)
    def test_exit(self):
        h,l,a=self.opened()
        with patch('bot.time.sleep'):h.exit('시간 종료')
        self.assertEqual(a['status'],'finished');self.assertEqual(self.api.p['long']['size'],'0')
    def test_tp(self):
        h,l,a=self.opened()
        self.api.normal[l['take']['id']].update(status='finished',left='0')
        self.api.p['long']['size']='0'
        with self.assertRaises(ClosePending):h.monitor()
        self.assertEqual(a['status'],'finished')
    def test_stop_triggered(self):
        h,l,a=self.opened()
        self.api.orders.clear();self.api.p['long']['size']='0'
        with self.assertRaises(ClosePending):h.monitor()
        self.assertEqual(a['status'],'finished')
    def test_daily(self):
        h,l,a=self.opened()
        self.w.data['guard']['block']=True;h.monitor()
        self.assertEqual(a['status'],'finished');self.assertEqual(l['sl'],a['price'])
    def test_stop(self):
        h,l,a=self.opened()
        self.w.command('stop',[self.i])
        self.assertEqual(a['status'],'finished');self.assertEqual(l['sl'],a['price'])
    def test_timeout(self):
        def lost(path,method='GET',body=None,**kw):
            r=self.api(path,method,body,**kw)
            if body and body.get('tif')=='gtc':raise TimeoutError()
            return r
        self.w.api=lost
        with self.assertRaises(TimeoutError):self.setup_order()
        self.b['run']=False
        Broker(self.w,self.b).monitor()
        self.assertEqual(self.api.normal['2']['status'],'finished')
        self.assertEqual(len([r for r in self.api.normal.values() if r['tif']=='gtc']),1)
    def test_first_partial(self):
        self.api.behavior='partial'
        h,l=self.setup_order()
        self.assertNotIn('rest',l);self.assertEqual(l['sl'],'99.60')
    def test_fixed(self):
        self.c.update(cap=100,lev=10,compound=False)
        self.assertEqual(size(self.c,-80),1000);self.assertEqual(size(self.c,10),1000)
        self.c.update(compound=True)
        self.assertEqual(size(self.c,-10),900)
    def test_wrong_order(self):
        h,l,a=self.opened()
        a['text']='t-other'
        with self.assertRaises(RuntimeError):h.cancel_rest()
        self.assertEqual(a['status'],'open')
    def test_crsi_both_sides(self):
        for d in (1,-1):
            self.c=test_pro.template(13)
            t=now();self.w.cache[('BTC_USDT','3m',t//180*180)]=(t,[])
            with patch('core.now',return_value=t),patch('core.crsi_series',return_value=[(100,10 if d==1 else 90)]):
                h,l,a=self.opened(d)
            self.assertNotIn('take',l)
            with patch('bot.time.sleep'):h.exit('지표 종료')
            self.assertEqual(a['status'],'finished')
            if d==1:self.setUp()
    def test_cancel_race(self):
        h,l,a=self.opened()
        def race(path,method='GET',body=None,**kw):
            if path=='/orders/'+a['id'] and method=='DELETE':
                a.update(left='0',status='finished')
                p=self.api.p['long'];n=D(p['size']);q=D(a['size'])
                p.update(size=str(n+q),entry_price=str((100*n+q*D(a['price']))/(n+q)))
            return self.api(path,method,body,**kw)
        h.api=race
        with patch('bot.time.sleep'):h.exit('시간 종료')
        self.assertEqual(self.api.p['long']['size'],'0');self.assertEqual(l['added'],a['size'])
    def test_late_fill_after_stop(self):
        h,l,a=self.opened();self.api.orders.clear()
        a.update(left='0',status='finished')
        self.api.p['long'].update(size=a['size'],entry_price=a['price'])
        with patch('bot.time.sleep'),self.assertRaises(RuntimeError):h.monitor()
        self.assertFalse(self.b['run']);self.assertEqual(self.api.p['long']['size'],'0')

class AmendStop(unittest.TestCase):
    setUp=Reservations.setUp
    setup_order=Reservations.setup_order
    opened=Reservations.opened
    def prepare(self,d,case):
        h,l,a=self.opened(d)
        h.track_tp(l,cancel=True)
        self.b['c']['kind']=13
        old=l['ids'][0]
        calls=[]
        def venue(path,method='GET',body=None,**kw):
            if method!='GET':calls.append((method,path))
            if method=='PUT':
                if case=='rejected':raise RuntimeError('rejected')
                if case=='late':self.late=body;return {}
                r=self.api(path,method,body,**kw)
                if case=='lost':raise TimeoutError()
                initial=self.api.orders[old]['initial']
                if case=='write_only':
                    initial.pop('auto_size')
                    initial.update(is_close=True,is_reduce_only=True)
                if case=='wrong_side':initial['auto_size']='close_short'
                if case=='partial':initial['size']=1
                if case=='wrong_type':
                    initial.pop('auto_size')
                    self.api.orders[old]['order_type']='close-short-position'
                if case=='wrong':self.api.orders[old]['trigger']['price_type']=0
                return r
            if path=='/price_orders' and hasattr(self,'late'):
                r=[dict(x,trigger=dict(x['trigger'])) for x in self.api.orders.values()]
                self.api('/price_orders/amend/'+old,'PUT',self.late)
                del self.late
                return r
            return self.api(path,method,body,**kw)
        h.api=venue
        return h,l,old,calls
    def test_crsi_exit_with_reserved_second(self):
        for d,case in [(1,'ok'),(-1,'lost'),(1,'late')]:
            with self.subTest(case=case):
                h,l,old,calls=self.prepare(d,case)
                with patch.object(h,'flatten') as market:
                    h.profit_limit(101 if d==1 else 99)
                    market.assert_not_called()
                self.assertEqual([x for x in calls if 'price_orders' in x[1]],[('PUT','/price_orders/amend/'+old)])
                self.assertEqual(l['ids'],[old])
                self.assertEqual(l['phase'],'active')
                self.assertTrue(h.has_stop('long' if d==1 else 'short',h.pending()))
                order=self.api.normal[l['take']['id']]
                self.assertEqual(order['tif'],'poc')
                self.assertTrue(order['reduce_only'])
                self.setUp()
    def test_gate_response_without_write_only_field(self):
        for d in (1,-1):
            with self.subTest(d=d):
                h,l,old,calls=self.prepare(d,'write_only')
                with patch.object(h,'flatten') as market:
                    h.profit_limit(101 if d==1 else 99)
                    market.assert_not_called()
                self.assertTrue(h.has_stop('long' if d==1 else 'short',h.pending()))
                self.assertEqual(self.api.normal[l['take']['id']]['tif'],'poc')
                self.assertEqual(l['ids'],[old])
            if d==1:self.setUp()
    def test_wrong_side(self):self.check_failure('wrong_side')
    def test_partial_stop(self):self.check_failure('partial')
    def test_wrong_type(self):self.check_failure('wrong_type')
    def test_rejected(self):
        for d in (1,-1):
            h,l,old,calls=self.prepare(d,'rejected')
            side='long' if d>0 else 'short'
            with patch.object(h,'flatten') as market:
                h.profit_limit(100+d)
                market.assert_not_called()
                self.assertEqual(self.api.normal[l['take']['id']]['tif'],'poc')
                self.assertTrue(h.has_stop(side,h.pending()))
                self.assertTrue(h.monitor())
                self.api.p[side]['mark_price']=l['localSL']
                self.assertFalse(h.monitor())
                market.assert_called_once_with(side)
                self.assertEqual(self.b['cause'],'손절')
            if d==1:self.setUp()
    def test_manual_change(self):
        for d in (1,-1):
            h,l,old,calls=self.prepare(d,'ok')
            price='99.48' if d>0 else '100.50'
            self.api.orders[old]['trigger']['price']=price
            with patch.object(h,'flatten') as market:
                self.assertTrue(h.monitor())
                self.assertEqual(l['sl'],price)
                h.profit_limit(100+d)
                market.assert_not_called()
                self.assertEqual(l['sl'],price)
                self.assertNotIn('PUT',[m for m,p in calls])
            if d==1:self.setUp()
    def test_manual_price_inside_reserve(self):
        h,l,old,calls=self.prepare(1,'ok')
        self.api.orders[old]['trigger']['price']='99.80'
        self.assertTrue(h.monitor())
        self.assertEqual(l['sl'],'99.80')
        self.assertNotIn('rest',l)
        self.assertNotEqual(self.api.p['long']['size'],'0')
        self.assertNotIn('PUT',[m for m,p in calls])
    def test_wrong_trigger(self):
        self.check_failure('wrong')
    def check_failure(self,case):
        h,l,old,calls=self.prepare(1,case)
        with patch.object(h,'flatten') as market,self.assertRaises(RuntimeError):
            h.profit_limit(101)
        market.assert_not_called()
        self.assertIn('stopError',self.b['pos'])
        self.assertNotEqual(self.api.p['long']['size'],'0')
        self.assertFalse(self.b['run'])
        self.assertNotIn('take',l)
        self.assertIn(old,self.api.orders)

class PairedDelay(unittest.TestCase):
    setUp=Reservations.setUp
    setup_order=Reservations.setup_order
    opened=Reservations.opened
    def test_delay_rejected_amend_retains_position(self):
        import time
        from types import SimpleNamespace
        h,l,a=self.opened()
        h.track_tp(l,cancel=True)
        self.b['c']['kind']=13
        self.w.desktop=SimpleNamespace(ready=True,last=time.monotonic()-25)
        self.assertTrue(self.w.sync_peer_state())
        calls=[]
        def venue(path,method='GET',body=None,**kw):
            if method=='PUT':raise RuntimeError('not applied')
            if path=='/orders' and method=='POST':calls.append(body)
            return self.api(path,method,body,**kw)
        h.api=venue
        with patch('bot.time.sleep'):
            self.assertTrue(h.monitor())
        self.assertEqual(a['status'],'finished')
        self.assertTrue(self.b['run'])
        self.assertTrue(h.has_stop('long',h.pending()))
        self.assertIn('localSL',l)
        self.assertNotEqual(self.api.p['long']['size'],'0')
        self.assertEqual(calls,[])
        self.w.desktop.last=time.monotonic()
        self.assertTrue(self.w.sync_peer_state())
        self.assertFalse(self.w.peer_blocked())
        self.assertTrue(self.b['run'])
        h.profit_limit(101)
        self.assertEqual([o['tif'] for o in calls],['poc'])
    def test_user_stop_during_delay(self):
        import time
        from types import SimpleNamespace
        self.w.desktop=SimpleNamespace(ready=True,last=time.monotonic()-25)
        self.w.sync_peer_state()
        self.w.cycle(self.b)
        self.assertIn('진입 보류',self.b['note'])
        self.w.command('stop',[self.i])
        self.w.desktop.last=time.monotonic()
        self.w.sync_peer_state()
        self.assertFalse(self.b['run'])
