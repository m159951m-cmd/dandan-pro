import unittest
from unittest.mock import Mock
import core,closed,mobile
def sample(end=1700000000,gain='2.1'):
    return dict(contract='BTC_USDT',side='long',pnl=gain,time=end,first_open_time=int(end)-180,max_size='4',pnl_fee='-0.3',pnl_fund='0.01',long_price='100',short_price='101')
class Account(unittest.TestCase):
    def test_duplicate(self):
        r=sample();other=sample(1700000010,'-2')
        api=Mock(return_value=[r,other])
        rows,skip=closed.fetch(api,1699990000,1700000100)
        self.assertEqual(skip,0);self.assertEqual(len(rows),2)
        rows.update(closed.fetch(api,1699990000,1700000100)[0]);self.assertEqual(len(rows),2)
        b=dict(c=dict(coin='BTC'),hist=[closed.parse(r)])
        for legacy in (False,True):
            if legacy:b['hist'][0].pop('closekey')
            more=closed.extras(dict(closed=rows,bots={'test':b}))
            self.assertEqual(len(more),1);self.assertEqual(more[0]['net'],-2)
            self.assertEqual(closed.rate(more+b['hist']),'50.0%')
    def test_pages(self):
        api=Mock(side_effect=[[sample(1700000000+i) for i in range(100)],[sample(1700000123),{}]])
        rows,skip=closed.fetch(api,1699999000,1700000200)
        self.assertEqual((len(rows),skip),(101,1));self.assertEqual(api.call_args.kwargs['offset'],100)
    def test_open(self):
        r=closed.parse(sample())
        b=dict(c=dict(coin='BTC'),hist=[],leg=dict(opened=r['start'],entry=r['entry']),side=1)
        self.assertFalse(closed.extras(dict(closed={'r':r},bots={'b':b})))
    def test_aggregate(self):
        relay=mobile.Relay(None);relay.rec={'resume':True};relay.capture({},0,'paper',[closed.parse(sample())])
        self.assertEqual(relay.data['wins'],1);self.assertEqual(relay.data['botWins'],0)
        self.assertEqual(relay.data['history'][0]['name'],'수동·기타')
class Resume(unittest.TestCase):
    def setUp(self):
        w=self.w=core.Worker('paper');w.ok=True;w.relay.rec={'resume':True}
        c=core.template();i=core.configbook(w.data,c)
        self.b=w.bots[i];self.b['started']=core.now()-100
        self.cmd=dict(session=w.relay.session,id='b'*32,action='resume',bot=i,mode='paper',coin=c['coin'],cap=c['cap'],lev=c['lev'],expires=core.now()+45)
        w.relay.pending_start=self.cmd['id']
    def test_ok(self):
        self.w.remote(self.cmd);self.assertTrue(self.b['run'])
        self.w.command('stop',[self.cmd['bot']])
        with self.assertRaises(RuntimeError):self.w.remote(self.cmd)
    def test_denied(self):
        for changes in [dict(mode='live'),dict(cap=-1),dict(action='start'),dict(expires=core.now()-1),dict(session='x')]:
            with self.assertRaises(RuntimeError):self.w.remote(dict(self.cmd,**changes))
        self.w.relay.rec['resume']=False
        with self.assertRaises(RuntimeError):self.w.remote(self.cmd)
        self.assertFalse(self.b['run'])
    def test_loss(self):
        self.w.data['guard']=dict(date=core.day(core.now()),block=True)
        with self.assertRaises(RuntimeError):self.w.remote(self.cmd)
        self.assertFalse(self.b['run'])
    def test_new(self):
        del self.b['started']
        with self.assertRaises(RuntimeError):self.w.remote(self.cmd)
