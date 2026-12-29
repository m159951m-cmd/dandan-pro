import unittest,copy
from unittest.mock import patch
import test_pro
from core import configbook,template,loss_status,now,day,Worker

class Daily(unittest.TestCase):
    setUp=test_pro.Tests.setUp
    def set_daily(self,rate=20,mode='balance',balance=150):
        with patch.object(self.w,'api',return_value=dict(position_mode='dual',total=str(balance))):
            self.w.command('daily',rate,mode)
    def test_staggered(self):
        self.set_daily()
        self.assertEqual(self.w.data['guard']['limit'],10)
        j=configbook(self.w.data,dict(template(),cap=100))
        self.w.command('start',[j])
        g=self.w.data['guard'];self.assertEqual(g['limit'],30)
        self.assertTrue(self.w.losscheck(138))
        self.assertIn('18.0000',loss_status(self.w.data))
        self.assertFalse(self.w.losscheck(120))
        self.set_daily(balance=120);self.assertTrue(g['block'])
    def test_migrate_and_reapply(self):
        g=self.w.data['guard']=dict(date=day(now()),bal=150,cap=50,block=True)
        self.set_daily(balance=142)
        self.assertFalse(g['block']);self.assertEqual(g['bal'],150)
        self.set_daily(10,balance=142);self.assertTrue(g['block'])
        self.set_daily(20,balance=142);self.assertFalse(g['block'])
        self.assertEqual(self.api.count,0)
    def test_realized_versions(self):
        t=now()
        self.w.bots['old']=dict(self.b,run=False,archive=True,hist=[dict(net=-12,end=t),dict(net=-100,end=t-86400)])
        self.b['hist']=[dict(net=3,end=t)]
        self.set_daily(mode='realized')
        g=self.w.data['guard'];self.assertEqual(g['loss'],9)
        self.assertTrue(self.w.losscheck(50))
        self.b['hist'].append(dict(net=-1,end=t))
        self.assertFalse(self.w.losscheck(150))
    def test_restart(self):
        self.set_daily();self.w.losscheck(135);self.w.store()
        self.w.load(999);self.assertFalse(self.w.bots[self.i]['run'])
        self.assertTrue(self.w.data['guard']['block'])
        self.set_daily(balance=145)
        self.w.command('start',[self.i])
        self.assertFalse(self.w.data['guard']['block'])
    def test_midnight(self):
        self.set_daily();self.assertFalse(self.w.losscheck(129))
        with patch('core.now',return_value=now()+86400):
            self.assertTrue(self.w.losscheck(129));self.assertEqual(self.w.data['guard']['bal'],129)
    def test_stopped_position(self):
        self.set_daily();self.b.update(run=False,pos={'d':1})
        self.assertFalse(self.w.losscheck(140))
    def test_failure_keeps_limit(self):
        self.set_daily();self.w.losscheck(130);before=copy.deepcopy(self.w.data)
        with patch.object(self.w,'api',side_effect=TimeoutError()),self.assertRaises(TimeoutError):self.w.command('daily',10,'realized')
        self.assertEqual(before,self.w.data)
    def test_bad_rate(self):
        for x in [0,21,float('nan')]:
            with self.assertRaises(RuntimeError):self.set_daily(x)
