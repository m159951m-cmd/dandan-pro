import unittest,time
from unittest.mock import MagicMock,patch
import test_pro
from core import C,now,HistoryDelay,GateFailure,Gate
class Recovery(unittest.TestCase):
    setUp=test_pro.Tests.setUp
    enter=test_pro.Tests.enter
    def delayed(self):
        h=self.enter();l=self.b['leg']
        self.api.normal['2'].update(left='0',status='finished')
        self.api.p['long']['size']='0'
        self.record=dict(time=now(),contract=C,side='long',first_open_time=l['opened'],max_size=l['n'],long_price='100',short_price='100.70',pnl_fee='-.005',pnl_fund='0',pnl='.08')
        with self.assertRaises(HistoryDelay):h.monitor()
        self.assertTrue(self.b['run']);self.assertIn('retryUntil',self.b)
    def tick(self):
        def read(path,method='GET',*args,**kw):
            self.assertEqual(method,'GET')
            return self.api(path,method,*args,**kw)
        self.w.api=read;self.w.cycle(self.b)
    def test_delayed(self):
        self.delayed();self.tick()
        self.assertFalse(self.b['hist'])
        self.api.record=[self.record];self.tick()
        self.assertTrue(self.b['run']);self.assertEqual(len(self.b['hist']),1)
        self.assertIn('retryUntil',self.b);self.tick()
        self.assertNotIn('retryUntil',self.b);self.assertTrue(self.b['run'])
        self.assertIn('다음 신호',self.b['note'])
    def test_stop(self):
        self.delayed();self.w.command('stop',[self.i])
        self.api.record=[self.record];self.tick()
        self.assertFalse(self.b['run'])
    def test_deadline(self):
        self.delayed();self.b['retryUntil']=time.monotonic()-1
        self.tick();self.assertFalse(self.b['run'])
    def test_unexpected_order(self):
        self.delayed();self.api.normal['99']=dict(status='open')
        self.tick();self.assertFalse(self.b['run']);self.assertFalse(self.b['watch'])
    def test_wrong_size(self):
        self.delayed();self.api.record=[dict(self.record,max_size='2')]
        self.tick();self.assertFalse(self.b['run']);self.assertFalse(self.b['hist'])
    def test_unexpected_position(self):
        self.delayed();self.api.p['short']['size']='-1'
        self.tick();self.assertFalse(self.b['run'])
    def test_block(self):
        self.assertTrue(self.w.defer(self.b));self.w.losscheck(150);self.w.losscheck(145);self.assertTrue(self.w.data['guard']['block'])
        self.tick();self.assertFalse(self.b['run'])
    def test_expiry(self):
        self.assertTrue(self.w.defer(self.b));self.b['expiry']=now()-1
        self.tick();self.assertFalse(self.b['run'])
    def test_403(self):
        self.w.read_error(self.b,GateFailure('Gate GET /accounts HTTP 403 FORBIDDEN'))
        self.assertFalse(self.b['run'])
    def test_get_only(self):
        g=Gate('testnet','test','test');g.direct=False;g.http=MagicMock()
        for method in ('GET','POST','DELETE'):
            g.http.open.side_effect=TimeoutError()
            with self.assertRaises(TimeoutError) as err:g('/orders',method,body={'price':'100'} if method=='POST' else None)
            self.assertEqual(bool(getattr(err.exception,'retry_read',False)),method=='GET')
            if method=='GET':
                self.w.read_error(self.b,err.exception)
                self.assertIn('retryUntil',self.b);self.tick()
                self.assertTrue(self.b['run']);self.assertNotIn('retryUntil',self.b)
    def test_open_position(self):
        self.enter();e=TimeoutError();e.retry_read=True
        self.w.read_error(self.b,e);self.assertFalse(self.b['run'])
    def test_reload(self):
        self.delayed();self.w.store();self.w.load(999)
        b=self.w.bots[self.i];self.assertFalse(b['run']);self.assertNotIn('retryUntil',b)

class Continuous(unittest.TestCase):
    setUp=test_pro.Tests.setUp
    enter=test_pro.Tests.enter
    tick=Recovery.tick
    delayed=Recovery.delayed
    def start_phone(self):
        self.w.command('stop',[self.i])
        self.w.phoneSession=True
        self.b['c'].update(duration=15,limit=1)
        self.w.command('start',[self.i])
        self.assertTrue(self.b['continuous'])
        self.assertEqual(self.b['expiry'],0)
    def test_repeated(self):
        self.start_phone();self.delayed()
        self.b['retryUntil']=time.monotonic()-1
        self.tick();self.assertTrue(self.b['run'])
        self.api.record=[self.record]
        self.tick();self.tick()
        self.assertTrue(self.b['run'] and self.b['watch'])
        self.assertNotIn('leg',self.b)
        self.assertNotIn('retryUntil',self.b)
        self.assertEqual(len(self.b['hist']),1)
    def test_user_stop(self):
        self.start_phone();self.delayed()
        self.w.command('stop',[self.i])
        self.api.record=[self.record];self.tick()
        self.assertFalse(self.b['run'])
    def test_block(self):
        self.start_phone()
        self.w.losscheck(150);self.w.losscheck(20)
        self.assertTrue(self.w.defer(self.b));self.tick()
        self.assertTrue(self.w.data['guard']['block'])
        self.assertIn('한도',self.b['note'])
    def test_missing_tp_readonly(self):
        self.start_phone()
        h=self.enter();l=self.b['leg']
        self.api.normal['2'].update(left='0',status='finished')
        self.api.orders.clear()
        self.api.p['long']['size']='0'
        self.api.record=[dict(time=now(),contract=C,side='long',first_open_time=l['opened'],max_size=l['n'],long_price='100',short_price='100.70',pnl_fee='-.005',pnl_fund='0',pnl='.08')]
        with patch('core.Broker.monitor',side_effect=GateFailure('Gate GET /orders/2 HTTP 404 ORDER_NOT_FOUND')):
            self.tick()
        self.assertTrue(self.b['closePending']);self.assertFalse(self.b['hist'])
        self.tick();self.tick()
        self.assertTrue(self.b['run'])
        self.assertEqual(len(self.b['hist']),1)
