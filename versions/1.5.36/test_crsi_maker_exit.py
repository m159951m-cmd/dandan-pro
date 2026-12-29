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
