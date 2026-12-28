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
