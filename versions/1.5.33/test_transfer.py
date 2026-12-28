import copy, json, tempfile, time, unittest, threading, queue
from pathlib import Path
from unittest.mock import patch
import core, transfer, test_pro

class Transfer(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.a=self.worker('phone')
        self.b=self.worker('desktop')
        self.a.galaxy=transfer.Galaxy(self.a)
        self.g=self.a.galaxy
        self.i=core.configbook(self.a.data,core.template())
        self.a.command('start',[self.i])
        self.cfg=dict(session='session',account='testnet-999',owned=False)
        self.b.desktop=transfer.Desktop(self.b,self.cfg)
        self.client=self.b.desktop
        self.client.save=lambda:None
        self.client.call=lambda op,**kwargs:copy.deepcopy(self.g.transition(dict(op=op,session='session',**kwargs)))
    def worker(self,name):
        w=core.Worker('testnet')
        root=Path(self.tmp.name)/name
        root.mkdir()
        with patch.object(core,'HOME',root):w.load(999)
        w.api=test_pro.Venue()
        w.total=150
        return w
    def test_return(self):
        self.client.claim()
        self.assertEqual(json.loads(self.a.path.read_text())['desktopOwner'],'session')
        self.assertTrue(self.b.bots[self.i]['run'])
        self.b.command('stop',[self.i])
        self.client.release()
        self.assertFalse(self.g.remote)
        self.assertFalse(self.a.bots[self.i]['run'])
        self.assertNotIn('desktopOwner',json.loads(self.a.path.read_text()))
    def test_duplicate(self):
        self.client.claim()
        self.g.last=-1e9
        with self.assertRaises(ValueError):self.g.transition(dict(op='claim',session='other'))
        self.assertTrue(self.g.remote)
    def test_unknown_position(self):
        self.a.api.p['short']['size']='-1'
        with self.assertRaises(RuntimeError):self.client.claim()
        self.assertFalse(self.g.remote)
    def test_lost_reply(self):
        self.client.claim()
        def fail(op,**kwargs):
            if op=='check':return dict(done=True)
            self.g.transition(dict(op=op,session='session',**kwargs))
            raise TimeoutError()
        self.client.call=fail
        with self.assertRaises(TimeoutError):self.client.release()
        self.assertFalse(self.client.ready)
        self.assertFalse(self.g.remote)
        with self.assertRaises(RuntimeError):self.b.command('start',[self.i])
    def test_recover_first_claim(self):
        self.g.transition(dict(op='claim',session='session'))
        self.client.claim()
        self.assertTrue(self.client.ready)
    def test_round_trip(self):
        self.assertEqual(self.a.data,transfer.decode(transfer.encode(self.a.data)))
    def test_position(self):
        bot=self.a.bots[self.i]
        core.Broker(self.a,bot).open((1,22,100,100,'',[22]),core.now(),50,self.a.api.m)
        self.b.api=self.a.api
        self.client.claim()
        self.assertTrue(self.b.bots[self.i]['leg']['take'])
        self.client.release()
        self.assertTrue(self.a.bots[self.i]['watch'])
