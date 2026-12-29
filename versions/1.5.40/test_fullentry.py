import unittest,test_pro
from decimal import Decimal as D
from core import Broker
class Venue(test_pro.Venue):
    def __call__(self,path,method='GET',body=None,**kw):
        if method=='POST' and path=='/orders' and body['tif']=='fok':
            self.count+=1
            size=body['size'];left=size if self.behavior=='unfilled' else '0'
            if left=='0':
                self.p['long' if D(size)>0 else 'short'].update(size=size,entry_price=body['price'] if self.behavior!='better' else '100')
            r=dict(body,id=str(self.count),status='finished',left=left)
            self.normal[str(self.count)]=r
            return r.copy()
        return super().__call__(path,method,body,**kw)
class Full(unittest.TestCase):
    enter=test_pro.Tests.enter
    def setUp(self):
        test_pro.Tests.setUp(self)
        self.api=self.w.api=Venue()
        self.b['c'].update(fullEntry=True,splitEntry=True)
    def test_long(self):
        self.enter()
        self.assertEqual(self.api.normal['1']['price'],'100.01')
        self.assertEqual(self.api.normal['1']['size'],'1249')
        self.assertEqual(self.api.normal['2']['tif'],'gtc')
        self.assertTrue(self.api.orders)
    def test_short(self):
        self.enter(-1)
        self.assertEqual(D(self.api.normal['1']['price']),D('100.00'))
        self.assertEqual(self.api.normal['1']['size'],'-1250')
        self.assertTrue(self.api.orders)
    def test_improved(self):
        self.api.behavior='better';self.enter()
        self.assertEqual(D(self.b['leg']['firstPrice']),100)
        self.assertTrue(self.api.orders)
    def test_empty(self):
        self.api.behavior='unfilled';self.enter()
        self.assertFalse(self.b.get('leg'));self.assertFalse(self.api.orders);self.assertEqual(self.api.count,1)
