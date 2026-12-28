"""RSI-only presets: historical inputs and fake exchange only."""
import unittest,copy
from unittest.mock import patch
import rules
from rules import *
from core import Worker,valid,configbook,Broker
import test_pro

class RsiPresets(unittest.TestCase):
    def test_defaults(self):
        for k in RSI_KINDS:
            c=template(k);valid(c)
            self.assertFalse(is_patrick(c))
            self.assertTrue(all(rule[0] in RSI_METRICS for rule in c['L']+c['S']))
            self.assertEqual(c['limit'],0)
            self.assertEqual(c['duration'],0)
            self.assertGreater(c['lossN'],0)
            self.assertGreater(c['rest'],0)
            self.assertFalse(c['splitEntry'])
            self.assertFalse(c['center'])
    def test_legacy_kind_ids(self):
        self.assertEqual(PATRICK_KINDS,(6,7,8))
        for k in range(9):
            self.assertEqual(template(k)['kind'],k)
            self.assertFalse(is_rsi(template(k)))
    def test_exact_crossings(self):
        def v(r,hi=57,lo=43):return [r]+[0]*17+[hi,lo]
        cases=[(9,34,35,1),(9,66,65,-1),(10,54,55,1),
               (10,46,45,-1),(11,49,50,1),(11,51,50,-1),
               (12,49,56,1),(12,51,44,-1)]
        for k,a,b,d in cases:
            c=template(k);key='L' if d==1 else 'S';other='S' if d==1 else 'L'
            self.assertTrue(match(c,key,v(a),v(b)))
            self.assertFalse(match(c,other,v(a),v(b)))
            self.assertFalse(match(c,key,v(b),v(b)))
        self.assertFalse(match(template(11),'L',v(49,54),v(50,54)))
        self.assertFalse(match(template(11),'S',v(51,57,46),v(50,57,46)))
    def test_rsi_only_validation(self):
        for changed in (dict(L=[[1,2,30]]),dict(center=True),dict(S=[[0,3,101]])):
            with self.assertRaises(RuntimeError):valid(dict(template(9),**changed))
    def test_no_lookahead_and_previous_window(self):
        c=template(11)
        rows,t=history(None,c,0,None)
        rows=rows[:160];out=dict(features(c,rows))
        for i in range(70,160,7):
            self.assertEqual(out[i],list(features(c,rows[:i+1]))[-1][1])
            self.assertAlmostEqual(out[i][5][18],max(out[j][1] for j in range(i-8,i)))
            self.assertAlmostEqual(out[i][5][19],min(out[j][1] for j in range(i-8,i)))
    def test_more_signals_and_no_duplicate_timestamp(self):
        for coin in ('BTC','ETH'):
            c=dict(template(12),coin=coin)
            rows,t=history(None,c,0,None)
            def all_signals(cfg):return [(i,z[0]) for i,z in features(cfg,rows) if rows[i][0]>=t and z[0]]
            s=all_signals(c)
            self.assertGreater(len(s),len(all_signals(dict(template(1),coin=coin,tf='3m'))))
            self.assertEqual(len(s),len(set(i for i,d in s)))
            for d in (1,2):
                self.assertTrue(all(x[1]==(1 if d==1 else -1) for x in all_signals(dict(c,direction=d))))
    def test_no_forced_trade_flat(self):
        c=template(12);rows=[(i*180,100,100,100,100,10) for i in range(500)]
        self.assertFalse(any(z[0] for i,z in features(c,rows)))
    def test_simulated_reentry(self):
        c=dict(template(12),cool=1,lossN=3)
        rows,t=history(None,c,0,None)
        tr=simulate(c,rows,t,maker=.0002)
        self.assertGreater(len(tr),1)
        self.assertTrue(all({'entry','out','fees','net'}<=r.keys() for r in tr))
        self.assertTrue(all(b['start']>=a['end'] for a,b in zip(tr,tr[1:])))

class RsiWorker(unittest.TestCase):
    def test_closed_position_restarts_only_on_fresh_signal(self):
        w=Worker('paper');w.ok=True
        i=configbook(w.data,template(12));b=w.bots[i]
        base=1800000000
        self.assertEqual(base%180,0)
        clock=[base-10];price=[100.]
        calls=[]
        def api(path,**kw):
            self.assertTrue(kw['public'])
            calls.append(path)
            if path.startswith('/contracts'):return dict(last_price=price[0],mark_price=price[0])
            cut=(clock[0]-3)//180*180
            return [dict(t=cut-(500-j)*180,o=100,h=101,l=99,c=100,v=10) for j in range(500)]
        w.api=api
        with patch('core.now',side_effect=lambda:clock[0]),patch('core.features',return_value=[(499,(1,55.,100.,100.,'조건',[55.]+[50.]*19))]):
            w.command('start',[i])
            clock[0]=base+10;w.cycle(b);self.assertIn('pos',b)
            clock[0]=base+20;price[0]=101.;w.cycle(b)
            self.assertNotIn('pos',b);self.assertTrue(b['run']);self.assertEqual(len(b['hist']),1)
            clock[0]=base+25;price[0]=100.;w.cycle(b);self.assertNotIn('pos',b)
            clock[0]=base+190;w.cycle(b);self.assertIn('pos',b)
            self.assertTrue(b['run'])

class RsiBroker(unittest.TestCase):
    setUp=test_pro.Tests.setUp
    def test_price_stop_not_patrick(self):
        c=template(9);self.b['c']=c
        h=Broker(self.w,self.b)
        h.open((1,35,100,100,'RSI',[35]+[0]*19),now(),50,self.api.m)
        self.assertTrue(99.65<=float(self.b['leg']['sl'])<=99.66)
        self.assertTrue(100.60<=float(self.b['leg']['take']['price'])<=100.61)
        self.assertNotIn('boxLevels',self.b['pos'])
        self.assertTrue(self.b['run'])
    def test_live_path_with_fake_venue(self):
        self.w.command('stop',[self.i])
        self.w.mode='live'
        new_id=configbook(self.w.data,template(12))
        b=self.w.bots[new_id]
        self.assertFalse(b['run'])
        self.w.command('start',[new_id])
        self.assertTrue(b['run'])
        self.assertEqual(self.api.count,0)
        h=Broker(self.w,b)
        h.open((-1,45,100,100,'RSI',[45]+[0]*19),now(),50,self.api.m)
        self.assertTrue(h.monitor())
        self.assertEqual(b['pos']['d'],-1)
        self.assertTrue(float(b['leg']['sl'])>100.01>float(b['leg']['take']['price']))
        self.assertTrue(self.api.normal['2']['reduce_only'])
        self.assertEqual(len(self.api.orders),1)
    def test_live_ui_confirmation(self):
        from gui import Desk
        from unittest.mock import Mock
        desk=Mock(mode='live',bots=self.w.bots)
        desk.env.text.return_value='실거래'
        self.b['c']=template(12)
        self.b['run']=False
        with patch('gui.selected',return_value=self.i),patch('gui.confirm',return_value=True),patch('gui.QInputDialog.getText',return_value=('NO',True)) as dialog:
            Desk.action(desk,'start')
            desk.worker.send.assert_not_called()
            dialog.return_value=('LIVE',True)
            Desk.action(desk,'start')
            desk.worker.send.assert_called_once_with('start',[self.i])

if __name__=='__main__':unittest.main()

class Connors(unittest.TestCase):
    setUp=test_pro.Tests.setUp
    def test_thresholds(self):
        c=template(13);valid(c)
        for r,d in [(70,-1),(75.51,-1),(30,1),(30.1,0),(69.99,0)]:
            self.assertEqual(crsi_signal(c,r,100)[0],d)
        self.assertEqual(crsi_signal(dict(c,direction=1),75,100)[0],0)
        self.assertEqual(crsi_signal(dict(c,direction=2),25,100)[0],0)
        self.assertEqual(list(crsi_series([100]*101)),[])
        self.assertEqual(list(crsi_series([100]*101+[101]))[-1][1],100)
        self.assertEqual(list(crsi_series([100]*101+[99]))[-1][1],0)
        self.assertEqual(list(crsi_series([100]*102))[-1][1],50)
    def replay(self,old,fill=True,reverse=False):
        self.w.command('stop',[self.i])
        self.w.mode='live'
        self.api.behavior='filled' if fill else 'unfilled'
        base=1800000000
        tick=[base+80]
        calls=[]
        def fake(path,*args,**kwargs):
            if path=='/candlesticks':
                return [dict(t=base-(500-j)*180,o=old,h=old,l=old,c=old,v=1) for j in range(500)]
            if path.startswith('/contracts/'):
                calls.append(path)
                if len(calls)==1:return dict(self.api.m,last_price='100.04' if reverse else '100')
            return self.api(path,*args,**kwargs)
        self.w.api=fake
        i=configbook(self.w.data,template(13));b=self.w.bots[i]
        with patch('core.now',side_effect=lambda:tick[0]),patch.object(self.w.cancel,'wait',return_value=True):
            self.w.command('start',[i])
            if reverse:
                with self.assertRaisesRegex(RuntimeError,'CRSI 범위 이탈'):self.w.cycle(b)
                self.assertEqual(self.api.count,0)
                return
            self.w.cycle(b)
            self.assertEqual(b['attemptCut'],base)
            if fill:
                self.assertEqual(b['pos']['d'],1 if old>100 else -1)
                self.assertEqual(len(self.api.orders),1)
                self.assertNotIn('take',b['leg']);self.assertEqual(len(self.api.normal),1)
                self.assertTrue(next(iter(self.api.orders.values()))['initial']['reduce_only'])
            else:
                tick[0]+=10;self.w.cycle(b)
                self.assertEqual(self.api.count,1)
                self.assertNotIn('pos',b)
    def test_intrabar_short(self):self.replay(99.99)
    def test_intrabar_long(self):self.replay(100.01)
    def test_unfilled_once(self):self.replay(99.99,False)
    def test_recheck(self):self.replay(100.02,reverse=True)
