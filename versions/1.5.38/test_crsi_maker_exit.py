from unittest import TestCase
import test_pro

class CrsiMakerExit(TestCase):
    setUp = test_pro.Tests.setUp
    enter = test_pro.Tests.enter

    def test_quote_is_reduce_only_and_remains_open(self):
        broker = self.enter()
        broker.track_tp(self.b['leg'], cancel=True)
        self.b['c']['kind'] = 13
        broker.post_tp('long', min_net_price='100.12')
        self.assertTrue(broker.monitor())
        order = self.api.normal[self.b['leg']['take']['id']]
        self.assertEqual(order['price'], '100.12')
        self.assertEqual(order['tif'], 'poc')
        self.assertTrue(order['reduce_only'])
        self.assertEqual(order['status'], 'open')
        broker.exit('시간 종료')
        self.assertEqual(order['status'], 'finished')
        self.assertEqual(self.api.p['long']['size'], '0')

    def test_short_profit_cannot_flatten(self):
        broker=self.enter(-1)
        broker.track_tp(self.b['leg'], cancel=True)
        self.b['c']['kind']=13
        self.b['pos']['mark']=99.50
        broker.exit('CRSI 익절')
        broker.exit('CRSI 익절')
        order=self.api.normal[self.b['leg']['take']['id']]
        self.assertEqual(order['tif'],'poc')
        self.assertTrue(order['reduce_only'])
        self.assertEqual(self.api.count,3)
        self.assertNotEqual(self.api.p['short']['size'],'0')

from unittest.mock import patch
import core

class ProfitChoice(TestCase):
    setUp=test_pro.Tests.setUp
    enter=test_pro.Tests.enter
    def opened(self,d,crsi=False,split=False):
        c=self.b['c'];c.update(marketTP=True,splitEntry=split)
        h=self.enter(d)
        if crsi:
            c.update(core.template(13));c.update(marketTP=True,splitEntry=split)
            c['lev']=5
        self.assertNotIn('take',self.b['leg'])
        return h
    def fixed(self,d):
        h=self.opened(d)
        side='long' if d>0 else 'short'
        with patch('bot.time.sleep'),patch.object(h,'api',wraps=self.api) as api:
            self.assertTrue(h.monitor())
            self.api.p[side]['mark_price']=str(100+d)
            self.assertFalse(h.monitor())
            calls=[a.args[2] for a in api.call_args_list if a.args[:2]==('/orders','POST')]
            self.assertEqual(calls,[core.closing(side,h.contract)])
            self.assertEqual(self.api.p[side]['size'],'0')
            self.assertEqual(self.b['cause'],'익절 · 시장가')
    def test_fixed_long(self):self.fixed(1)
    def test_fixed_short(self):self.fixed(-1)
    def test_crsi_split(self):
        h=self.opened(1,True,True)
        order=self.api.normal[self.b['leg']['rest']['id']]
        self.api.p['long']['mark_price']='101'
        with patch('bot.time.sleep'),patch.object(self.w.feeCache,'quote',return_value={}):
            h.exit('CRSI 익절')
        self.assertEqual(order['status'],'finished')
        self.assertEqual(self.b['cause'],'CRSI 익절 · 시장가')
        self.assertEqual(self.api.p['long']['size'],'0')
    def test_cost_recheck(self):
        h=self.opened(-1,True)
        with patch.object(self.w.feeCache,'quote',return_value={}),patch.object(h,'flatten') as close:
            h.profit_limit(99)
            close.assert_not_called()
            self.api.p['short']['mark_price']='99'
            h.profit_limit(99)
            h.profit_limit(99)
            close.assert_called_once_with('short')
    def test_invalid_mode(self):
        with self.assertRaises(RuntimeError):core.valid(dict(self.c,marketTP='false'))
    def test_fees(self):
        p=dict(entry=100,qty=1,d=1)
        self.assertGreater(core.settle(p,1,101,'익절',maker=.0002)['net'],core.settle(p,1,101,'익절',maker=.0002,market_tp=True)['net'])
