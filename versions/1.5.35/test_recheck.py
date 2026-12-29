import unittest.mock
import unittest,tempfile,json
from pathlib import Path
from core import Worker,active,persist
from test_account import sample
class Recovery(unittest.TestCase):
    def setUp(self):
        d=tempfile.TemporaryDirectory();self.addCleanup(d.cleanup)
        w=self.w=Worker('live');w.path=Path(d.name)/'live-7.json';w.ok=True
        self.r=dict(sample(),contract='ETH_USDT',side='short',max_size='31',short_price='1591.77')
        w.bots['x']=dict(v=5,c=dict(name='rsi',coin='ETH',cool=3,lossN=0),side=-1,run=False,watch=False,
            leg=dict(phase='active',opened=self.r['first_open_time'],entry='1591.77',n='-31'),
            pos=dict(d=-1,start=self.r['first_open_time']),hist=[])
        persist(w.path,w.data)
        self.fail='';self.calls=0;w.api=self.api
    def api(self,path,method='GET',**kw):
        self.assertEqual(method,'GET')
        if path=='/accounts':return dict(user=7,total='100',position_mode='dual')
        if path=='/dual_comp/positions/ETH_USDT':
            self.calls+=1
            if self.fail=='403':raise RuntimeError('403')
            return [dict(contract='ETH_USDT',mode='dual_'+side,size='-31' if side=='short' and self.fail==str(self.calls) else '0') for side in ['long','short']]
        if path=='/position_close':return [] if self.fail=='missing' else [self.r]
        self.assertIn(path,['/orders','/price_orders']);self.assertEqual(kw['status'],'open')
        return [{}] if self.fail==path else []
    def test_flat(self):
        self.w.cancel.set()
        self.w.command('recheck','x')
        self.assertEqual(self.calls,2)
        b=json.loads(self.w.path.read_text())['bots']['x']
        self.assertFalse(active(b));self.assertEqual(len(b['hist']),1)
        self.assertEqual(len(list(self.w.path.parent.glob('*.bak'))),1)
        self.w.command('update','test')
        with self.assertRaises(RuntimeError):self.w.command('recheck','x')
    def test_block(self):
        before=self.w.path.read_bytes()
        for case in ['1','2','403','/orders','/price_orders','missing']:
            self.fail=case;self.calls=0
            with self.assertRaises(RuntimeError):self.w.command('recheck','x')
            self.assertTrue(active(self.w.bots['x']))
            self.assertEqual(before,self.w.path.read_bytes())
            with self.assertRaises(RuntimeError):self.w.command('update','test')
    def test_running(self):
        self.w.bots['x']['run']=True
        with self.assertRaises(RuntimeError):self.w.command('recheck','x')
        self.assertEqual(self.calls,0)

    def test_managing(self):
        self.w.bots['x']['watch']=True
        self.w.bots['other']=dict(run=True,hist=[])
        self.w.command('recheck','x')
        self.assertTrue(self.w.bots['other']['run'])
        self.assertFalse(active(self.w.bots['x']))
    def test_404(self):
        from core import Broker,GateFailure
        from unittest.mock import patch
        b=self.w.bots['x'];b['c']['tf']='1m';b['c']['lev']=5;b['c'].update(roi=False,sl=1,tp=1)
        b['leg']['take']={'id':'123'};b.update(run=True,watch=True,expiry=0)
        with patch.object(Broker,'monitor',side_effect=GateFailure('Gate GET /orders/123 HTTP 404 ORDER_NOT_FOUND')):
            self.w.cycle(b)
        self.assertFalse(active(b));self.assertEqual(len(b['hist']),1)
    def split_case(self):
        b=self.w.bots['x'];b['leg'].update(added='15',tick='0.01',wantedFilled='-31')
        self.r['short_price']='1591.778'
        return b
    def test_split_tick(self):
        from core import reconcile,ClosePending
        b=self.split_case()
        with self.assertRaises(ClosePending):reconcile(self.api,b)
        self.w.command('recheck','x')
        self.assertEqual(self.calls,2)
        self.assertEqual(len(self.w.bots['x']['hist']),1)
        self.assertFalse(active(self.w.bots['x']))
    def test_ambiguous_split(self):
        b=self.split_case()
        self.w.api=lambda path,**kw:[self.r,self.r] if path=='/position_close' else self.api(path,**kw)
        with self.assertRaisesRegex(RuntimeError,'여러 건'):self.w.command('recheck','x')
        self.assertTrue(b['closePending']);self.assertTrue(active(b))
    def test_wrong_record(self):
        b=self.split_case()
        for k,v,reason in [('short_price','1591.79','평단'),('max_size','30','수량'),('first_open_time',0,'시각')]:
            orig=self.r[k];self.r[k]=v
            with self.assertRaisesRegex(RuntimeError,reason):self.w.command('recheck','x')
            self.assertTrue(active(b));self.r[k]=orig
    def interrupted(self):
        b=self.split_case()
        b['leg'].update(phase='protecting',strategy='maker12',wantedFilled='-31',ids=['99'])
        b['pos'].update(entry=1591.77,contracts=31.,qty=.031)
        return b
    def test_interrupted_split(self):
        b=self.interrupted()
        self.w.command('recheck','x')
        self.assertEqual(self.calls,2)
        self.assertFalse(active(b));self.assertFalse(b['run'])
        self.assertEqual(len(b['hist']),1)
        self.assertEqual(b['hist'][0]['net'],float(self.r['pnl']))
        self.assertEqual(len(list(self.w.path.parent.glob('*.bak'))),1)
    def test_interrupted_reject(self):
        b=self.interrupted()
        for case in ['1','2','403','/orders','/price_orders','missing']:
            self.fail=case;self.calls=0
            with self.assertRaises(RuntimeError):self.w.command('recheck','x')
            self.assertTrue(active(b));self.assertFalse(b['hist'])
    def test_interrupted_uncertain(self):
        b=self.interrupted()
        for field,value in [('phase','posting'),('adding',{'text':'pending'}),('wantedFilled','-30'),('n','31'),('entry','1520')]:
            with unittest.mock.patch.dict(b['leg'],{field:value}):
                with self.assertRaises(RuntimeError):self.w.command('recheck','x')
        self.assertEqual(self.calls,0)
        self.assertTrue(active(b))
