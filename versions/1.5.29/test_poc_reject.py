import unittest
from unittest.mock import patch
import test_pro
from core import GateFailure,configbook,template
from maker import post_only_rejected
ERROR='Gate POST /orders HTTP 400 ORDER_POC_IMMEDIATE'
class Rejected(unittest.TestCase):
    setUp=test_pro.Tests.setUp
    enter=test_pro.Tests.enter
    def reject(self,reduce=False):
        self.calls=[]
        def fake(path,method='GET',body=None,**kw):
            if path=='/orders' and method=='POST' and body['reduce_only']==reduce:
                self.calls.append(body);raise GateFailure(ERROR)
            return self.api(path,method,body,**kw)
        self.w.api=fake
    def test_sell(self):
        self.reject();self.enter(-1)
        self.assertEqual(len(self.calls),1)
        self.assertTrue(self.b['run']);self.assertNotIn('leg',self.b)
        self.assertNotIn('pos',self.b)
    def test_crsi(self):
        self.w.command('stop',[self.i])
        i=configbook(self.w.data,dict(template(13),splitEntry=True))
        b=self.w.bots[i];self.reject();raw=self.w.api
        base=1800000000
        def fake(path,*args,**kw):
            if path=='/candlesticks':
                return [dict(t=base-(500-j)*180,o=101,h=101,l=101,c=101,v=1) for j in range(500)]
            return raw(path,*args,**kw)
        self.w.api=fake
        with patch('core.now',return_value=base+80):
            self.w.command('start',[i])
            self.w.cycle(b);self.w.cycle(b)
        self.assertEqual(len(self.calls),1);self.assertEqual(self.calls[0]['tif'],'poc')
        self.assertTrue(b['run']);self.assertNotIn('leg',b);self.assertNotIn('pos',b)
        self.w.api=self.api;self.w.command('start',[self.i]);self.enter()
        self.assertIn('pos',self.b)
    def test_profit_reject(self):
        self.reject(True);h=self.enter()
        self.assertNotIn('take',self.b['leg'])
        self.assertTrue(h.has_stop('long',h.pending()))
        self.assertTrue(self.b['run'])
    def test_uncertain(self):
        for msg in (ERROR+'X',ERROR.replace('400','500'),ERROR.replace('POST','GET'),'HTTP 403 FORBIDDEN'):
            self.assertFalse(post_only_rejected(GateFailure(msg)))
