import unittest
from unittest.mock import patch
import test_pro
from core import now,C

class ExitSync(unittest.TestCase):
    setUp=test_pro.Tests.setUp
    enter=test_pro.Tests.enter
    def start(self,d=-1):
        self.h=self.enter(d)
        self.b['continuous']=True
        self.l=l=self.b['leg']
        self.side='long' if d>0 else 'short'
        self.p=self.api.p[self.side]
        self.take=self.api.normal[l['take']['id']]
        self.stop=self.api.orders.copy()
        self.api.orders.clear()
        self.l['localSL']='99.60' if d>0 else '100.40'
        self.record=dict(time=now(),contract=C,side=self.side,first_open_time=l['opened'],max_size=l['n'],long_price='100' if d>0 else '99',short_price='101' if d>0 else l['entry'],pnl_fee='-.005',pnl_fund='0',pnl='.48170')
        def readonly(path,method='GET',*args,**kwargs):
            self.assertEqual(method,'GET')
            return self.api(path,method,*args,**kwargs)
        self.w.api=self.h.api=readonly
    def fill(self):
        self.p['size']='0'
        self.take.update(left='0',status='finished')
        self.api.record=[self.record]
    def test_short_stop_disappears_before_final_fill(self):
        self.start()
        self.assertFalse(self.h.monitor())
        self.assertIn('보호',self.b['note'])
        self.fill()
        self.w.cycle(self.b)
        self.assertIn('retryUntil',self.b)
        self.w.cycle(self.b)
        self.assertTrue(self.b['run'])
        self.assertNotIn('retryUntil',self.b)
        self.assertEqual(len(self.b['hist']),1)
        self.assertEqual(self.b['hist'][0]['exitType'],'지정가 Post Only')
    def test_long_flat_on_recheck(self):
        self.start(1)
        original=self.h.pending
        def pending():
            self.fill()
            return original()
        with patch.object(self.h,'pending',side_effect=pending):
            self.assertFalse(self.h.monitor())
        self.assertTrue(self.b['run'])
        self.assertEqual(len(self.b['hist']),1)
    def test_persistent_missing_stop(self):
        self.start()
        self.assertFalse(self.h.monitor())
        with self.assertRaisesRegex(RuntimeError,'보호 주문'):self.h.monitor()
        self.assertFalse(self.b['run'])
        self.fill()
        self.h.monitor()
        self.assertFalse(self.b['run'])
        self.assertIn('보호 주문',self.b['note'])
    def test_bad_leverage(self):
        self.start()
        self.p['leverage']='2'
        with self.assertRaisesRegex(RuntimeError,'배율'):self.h.monitor()
        self.assertFalse(self.b['run'])
    def test_manual_stop(self):
        self.start();self.h.monitor()
        self.w.command('stop',[self.i]);self.fill()
        self.h.monitor()
        self.assertFalse(self.b['run'])
    def test_wrong_trigger(self):
        self.start()
        self.api.orders=self.stop
        next(iter(self.stop.values()))['trigger']['rule']=2
        with self.assertRaisesRegex(RuntimeError,'보호 주문'):self.h.monitor()
        self.assertFalse(self.b['run'])
    def test_unexpected_open_order(self):
        self.start();self.h.monitor();self.fill()
        self.api.normal['999']=dict(status='open',id='999')
        self.w.cycle(self.b);self.w.cycle(self.b)
        self.assertFalse(self.b['run'])
