"""Local tests. No Gate traffic or secrets."""
import unittest,tempfile
from unittest.mock import patch
import core
from core import *
class Venue:
    def __init__(self):
        self.p={s:dict(contract=C,mode='dual_'+s,size='0',entry_price='0',mark_price='100',leverage='5') for s in SIDES}
        self.m=dict(name=C,order_price_round='0.01',leverage_min='1',leverage_max='10',last_price='100',mark_price='100',order_size_min=1,order_size_max=1000000000,quanto_multiplier='0.001')
        self.normal={};self.behavior="filled";self.orders={};self.record=[];self.count=0;self.reject=False
    def __call__(self,path,method='GET',body=None,**kwargs):
        if path=='/accounts':return dict(position_mode='dual',total='150',available='150',user=999)
        if path=='/contracts/'+C:return self.m
        if path=='/dual_comp/positions/'+C:return list(self.p.values())
        if path=='/order_book':return dict(bids=[dict(p='100')],asks=[dict(p='100.01')])
        if path.startswith('/orders/'):
            k=path.split('/')[-1]
            row=next(r for i,r in self.normal.items() if i==k or r['text']==k)
            if method=='DELETE':row.update(status='finished',finish_as='cancelled')
            return dict(row)
        if path=='/orders':
            if method=='GET':return [r for r in self.normal.values() if r['status']=='open']
            if body.get('tif')=='ioc':
                assert body['reduce_only']
                self.p[body['auto_size'][6:]]['size']='0';return {}
            if body['tif']=='gtc':
                self.count+=1;i=str(self.count)
                self.normal[i]=dict(body,id=i,status='open',left=body['size'])
                return dict(self.normal[i])
            assert body['tif']=='poc'
            self.count+=1
            n=D(body['size']);i=str(self.count)
            left=n if body['reduce_only'] or self.behavior=='unfilled' else D(0)
            if not body['reduce_only'] and self.behavior=='partial':left=n//2
            if not body['reduce_only'] and left!=n:
                self.p['long' if n>0 else 'short'].update(size=str(n-left),entry_price=body['price'])
            r=dict(body,id=i,status='open' if left else 'finished',left=str(left))
            self.normal[i]=r
            return dict(r)
        if path=='/price_orders':
            if method=='GET':return list(self.orders.values())
            if self.reject:raise RuntimeError('rejected')
            i=str(len(self.orders)+1);self.orders[i]=dict(body,id=i);return self.orders[i]
        if path.startswith('/price_orders/amend/'):
            i=path.split('/')[-1]
            o=self.orders[i]
            assert method=='PUT' and body==dict(order_id=int(i),size=0,price='0',
                trigger_price=body['trigger_price'],price_type=1,auto_size=o['initial']['auto_size'])
            o['trigger']['price']=body['trigger_price']
            return {}
        if path.startswith('/price_orders/'):return self.orders.pop(path.rsplit('/',1)[1])
        if path=='/position_close':return self.record
        raise AssertionError(path)
class Tests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);p=patch.object(core,'HOME',Path(self.tmp.name));p.start();self.addCleanup(p.stop)
        self.c=template();self.w=Worker('testnet');self.w.api=self.api=Venue();self.w.load(999)
        self.i=configbook(self.w.data,self.c);self.b=self.w.bots[self.i];self.w.command('start',[self.i])
    def enter(self,d=1):
        h=Broker(self.w,self.b);h.open((d,22,100,100,'',[22]),now(),50,self.api.m);return h
    def btc15(self,split):
        self.b['c'].update(splitEntry=split,lev=15,cap=100,compound=False)
        for p in self.api.p.values():p.update(leverage='15',mark_price='48646.7')
        self.api.m.update(last_price='48646.7',mark_price='48646.7',leverage_max='20',quanto_multiplier='0.0001',order_price_round='0.1')
        with patch('core.book',return_value=(D('48646.7'),D('48646.8'))):
            Broker(self.w,self.b).open((1,22,48646.7,48646.7,'',[22]),now(),100,self.api.m)
    def test_split15(self):
        self.btc15(True)
        self.assertEqual(D(self.api.normal['1']['size']),154)
        self.assertTrue(self.b['leg']['second'])
    def test_single15(self):
        self.btc15(False)
        self.assertEqual(D(self.api.normal['1']['size']),308)
    def test_split_oversize(self):
        with patch('core.qty',return_value=D(308)),self.assertRaisesRegex(RuntimeError,'1차 목표 금액 초과'):self.btc15(True)
        self.assertFalse(self.api.normal)
    def test_split_unknown(self):
        with self.assertRaisesRegex(RuntimeError,'분할 설정 누락'):self.btc15(None)
        self.assertFalse(self.api.normal)
    def test_brackets(self):
        h=self.enter();self.assertTrue(h.monitor());self.assertEqual([o['trigger']['price'] for o in self.api.orders.values()],['99.60']);self.assertEqual(self.api.normal['2']['price'],'100.70');self.assertTrue(self.api.normal['2']['reduce_only'])
        self.assertTrue(conflict(self.b,[self.b],1));self.assertFalse(conflict(self.b,[self.b],-1))
        self.assertTrue(all(x['initial']['reduce_only'] for x in self.api.orders.values()))
    def test_unfilled(self):
        self.api.behavior='unfilled'
        with patch.object(self.w.cancel,'wait',return_value=True):self.enter()
        self.assertFalse(self.b.get('leg'));self.assertEqual(self.api.count,1)
        self.assertEqual(self.api.normal['1']['status'],'finished')
        self.assertFalse(self.api.orders)
    def test_partial(self):
        self.api.behavior='partial';h=self.enter()
        self.assertEqual(self.api.normal['1']['status'],'finished')
        self.assertEqual(D(self.api.normal['2']['size']),-D(self.api.p['long']['size']))
        self.assertTrue(h.monitor())
    def test_partial_tp(self):
        h=self.enter();r=self.api.normal['2'];n=D(self.b['leg']['n'])-1
        r['left']=str(-n);self.api.p['long']['size']=str(n)
        self.assertTrue(h.monitor());self.assertAlmostEqual(self.b['pos']['remain'],float(n)*.001)
        with patch('bot.time.sleep'):h.exit('시간 종료')
        self.assertEqual(self.api.p['long']['size'],'0')
        self.assertEqual(r['status'],'finished')
    def test_tp_closed(self):
        h=self.enter();r=self.api.normal['2'];r.update(left='0',status='finished');self.api.p['long']['size']='0'
        l=self.b['leg']
        self.api.record=[dict(time=now(),contract=C,side='long',first_open_time=l['opened'],max_size=l['n'],long_price='100',short_price='100.70',pnl_fee='-.005',pnl_fund='0',pnl='.08')]
        self.assertFalse(h.monitor());self.assertFalse(self.api.orders);self.assertEqual(self.b['hist'][0]['maker'],100)
    def test_unknown_entry(self):
        orig=self.api.__call__
        def lost(path,method='GET',body=None,**kw):
            r=orig(path,method,body,**kw)
            if path=='/orders' and method=='POST' and not body['reduce_only']:raise TimeoutError()
            return r
        self.w.api=lost
        with self.assertRaises(TimeoutError):self.enter()
        h=Broker(self.w,self.b);h.monitor();self.assertEqual(self.api.count,2);self.assertTrue(h.monitor())
    def test_maker_fees(self):
        p=dict(entry=100,qty=1,d=1)
        self.assertAlmostEqual(settle(p,5,101,'익절',.00075,.0002)['fees'],.0402)
        self.assertAlmostEqual(settle(p,5,99,'손절',.00075,.0002)['fees'],.09425)
    def test_protection_lost(self):
        h=self.enter();self.api.orders.clear()
        with self.assertRaisesRegex(RuntimeError,'보호 주문'):h.monitor()
        self.assertFalse(self.b['run'])
        self.assertEqual(self.api.normal['2']['status'],'open')
        self.assertNotEqual(self.api.p['long']['size'],'0')
    def test_explicit_rejection(self):
        def no_cross(path,method='GET',body=None,**kw):
            if path=='/orders' and method=='POST':raise GateFailure('POC_FILL_IMMEDIATELY')
            return self.api(path,method,body,**kw)
        self.w.api=no_cross;self.enter();self.assertNotIn('leg',self.b);self.assertNotIn('pos',self.b)
    def test_resume_uncertain(self):
        h=self.enter();self.w.load(999)
        b=self.w.bots[self.i];self.w.command('manage',[self.i])
        self.assertTrue(Broker(self.w,b).monitor());self.assertEqual(self.api.count,2)
    def test_partial_tp_repost(self):
        h=self.enter();o=self.api.normal['2'];n=D(self.b['leg']['n'])-2
        o.update(status='finished',left=str(-n));self.api.p['long']['size']=str(n)
        self.assertTrue(h.monitor());self.assertEqual(D(self.api.normal['3']['size']),-n)
        self.assertTrue(h.monitor());self.assertTrue(self.api.normal['3']['reduce_only'])
    def test_short(self):
        self.enter(-1);self.assertEqual([o['trigger']['price'] for o in self.api.orders.values()],['100.41']);self.assertEqual(self.api.normal['2']['price'],'99.30')
    def test_flat(self):
        br=self.enter();self.api.p['long']['size']='0';l=self.b['leg']
        with self.assertRaises(RuntimeError):br.monitor()
        self.assertEqual(self.b['hist'],[]);self.assertEqual(len(self.api.orders),0)
        self.api.record=[dict(time=now(),contract=C,side='long',first_open_time=l['opened'],max_size=l['n'],long_price='100',short_price='101',pnl_fee='-.01',pnl_fund='0',pnl='.09')]
        self.assertFalse(br.monitor());self.assertEqual(result(self.b),.09);self.assertNotIn('leg',self.b)
    @patch('bot.time.sleep',return_value=None)
    def test_no_protection(self,_):
        self.api.reject=True
        with self.assertRaises(RuntimeError):self.enter()
        self.assertEqual(self.api.p['long']['size'],'0')
    def test_external(self):
        self.api.p['short']['size']='-4'
        with self.assertRaises(RuntimeError):self.enter()
        self.assertEqual(self.api.count,0)
    def test_reload(self):
        self.enter();self.w.store();self.w.load(999);b=self.w.bots[self.i]
        self.assertFalse(b['run'] or b['watch']);self.assertTrue(b['pos'])
        with self.assertRaises(RuntimeError):self.w.command('delete',[self.i])
    def test_stop(self):
        self.enter();self.w.command('stop',[self.i]);self.assertTrue(self.b['watch']);self.assertFalse(self.b['run']);self.assertNotEqual(self.api.p['long']['size'],'0')
    def test_group(self):
        self.w.command('stop',[self.i]);j=configbook(self.w.data,dict(self.c,lev=3))
        with self.assertRaises(RuntimeError):self.w.command('start',[self.i,j])
        self.assertFalse(self.w.bots[self.i]['run'])
    def test_version(self):
        self.w.command('stop',[self.i]);j=configbook(self.w.data,dict(self.c,lev=3),self.i)
        self.assertTrue(self.b['archive']);self.assertEqual(self.w.bots[j]['v'],2)
    def test_loss(self):
        self.assertTrue(self.w.losscheck(100));self.assertFalse(self.w.losscheck(99.5));self.assertFalse(self.w.losscheck(110))
    def test_ks(self):
        t=int(datetime(2026,12,15,23,59,tzinfo=KST).timestamp());self.assertEqual(period(dict(duration=-1),t),t+60)
    def test_paper(self):
        w=Worker('paper');w.load(0);i=configbook(w.data,template());w.command('start',[i]);b=w.bots[i];b['started']=now()-360
        def api(path,**kw):
            self.assertTrue(kw['public'])
            if path.startswith('/contracts'):return self.api.m
            return [dict(t=(now()-3)//300*300-(500-j)*300,o=101,l=90,h=105,c=100 if j==499 else 101,v=30) for j in range(500)]
        w.api=api
        with patch('core.now',return_value=now()//300*300+10):
            w.cycle(b);self.assertIn('pos',b);self.api.m['mark_price']='102';self.api.m['last_price']='102'
            w.cycle(b);self.assertEqual(b['hist'][0]['exit'],'익절');self.assertGreater(result(b),0)
    def test_match(self):
        self.assertTrue(match(self.c,'L',[29],[30]));self.assertTrue(match(self.c,'S',[68],[70]))
        for o,a,b in [(2,29,30),(3,31,30)]:self.assertTrue(compare([0,o,30],[a],[b]));self.assertFalse(compare([0,o,30],[b],[a]))
    def test_backtest(self):
        for i in range(6):
            c=template(i);c['tf']='3m';rows,t=history(None,c,0,None);tr=simulate(c,rows,t)
            self.assertEqual(len(rows),3610);self.assertTrue(len(tr));self.assertTrue(all(t<=r['start']<=r['end'] for r in tr))
            if not i:self.assertEqual(len(tr),15);self.assertAlmostEqual(summary(tr,50)[1],-16.057544,4)
    def test_metrics(self):
        r=[dict(net=x,fees=.1,fund=0,start=1,end=61) for x in (2,-1,-2,3)]
        v=summary(r,100);self.assertEqual(v[:4],[2,2,4,50]);self.assertAlmostEqual(v[4],-3/102*100);self.assertEqual(v[12],2)
    def test_cool(self):
        st={};c=dict(self.c,lossN=2);throttle(c,st,0,-1);throttle(c,st,200,-1);self.assertEqual(st['cool'],1100)
    def test_single_direction(self):
        c=dict(self.c,tf='3m',direction=2);rows,t=history(None,c,0,None);self.assertEqual(set(r['d'] for r in simulate(c,rows,t)),{-1})
    def test_roi(self):
        self.assertAlmostEqual(value(dict(self.c,roi=True),'tp'),.0014)
    def test_no_private(self):
        w=Worker('paper');self.assertEqual(w.api.key,'')
if __name__=='__main__':unittest.main()
