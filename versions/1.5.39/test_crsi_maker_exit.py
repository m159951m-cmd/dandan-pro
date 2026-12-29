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
    def fixed(self,d):
        self.b['c']['marketTP']=True
        h=self.enter(d)
        side='long' if d>0 else 'short'
        self.api.p[side]['mark_price']=str(100+d)
        self.assertTrue(h.monitor())
        order=self.api.normal[self.b['leg']['take']['id']]
        self.assertEqual(order['tif'],'poc')
        self.assertTrue(order['reduce_only'])
        self.assertNotEqual(self.api.p[side]['size'],'0')
    def test_fixed_long(self):self.fixed(1)
    def test_fixed_short(self):self.fixed(-1)
    def test_crsi_split(self):
        self.b['c'].update(marketTP=True,splitEntry=True)
        h=self.enter(1)
        h.track_tp(self.b['leg'],cancel=True)
        self.b['c']['kind']=13
        order=self.api.normal[self.b['leg']['rest']['id']]
        self.api.p['long']['mark_price']='101'
        h.profit_limit(101)
        self.assertEqual(order['status'],'finished')
        self.assertEqual(self.api.normal[self.b['leg']['take']['id']]['tif'],'poc')
        self.assertNotEqual(self.api.p['long']['size'],'0')
    def test_stop_only(self):
        h=self.enter(-1)
        with patch('bot.time.sleep'),patch.object(h,'api',wraps=self.api) as api:
            h.exit('추적 손절')
            self.assertEqual([a.args[2] for a in api.call_args_list if a.args[:2]==('/orders','POST')],[core.closing('short',h.contract)])
    def test_timeout_limit_no_market_fallback(self):
        h=self.enter(1)
        orders=[]
        def venue(path,method='GET',body=None,**kw):
            if path=='/orders' and method=='POST':
                orders.append(body);return {}
            return self.api(path,method,body,**kw)
        h.api=venue
        with patch('bot.time.sleep'),self.assertRaisesRegex(RuntimeError,'미청산'):h.exit('시간 종료')
        self.assertEqual(len(orders),1)
        self.assertEqual(orders[0]['price'],'100')
        self.assertTrue(orders[0]['reduce_only'])
        self.assertTrue(h.has_stop('long',h.pending()))
    def test_no_market_entry(self):
        g=core.Gate('testnet')
        with patch.object(g.http,'open') as send:
            with self.assertRaises(RuntimeError):g('/orders','POST',dict(price='0',size=1,tif='ioc'))
            send.assert_not_called()
    def test_invalid_mode(self):
        with self.assertRaises(RuntimeError):core.valid(dict(self.c,marketTP='false'))
    def test_fees(self):
        p=dict(entry=100,qty=1,d=1)
        self.assertGreater(core.settle(p,1,101,'익절',maker=.0002)['net'],core.settle(p,1,101,'익절',maker=.0002,market_tp=True)['net'])
