import unittest
from decimal import Decimal as D
from unittest.mock import patch
import livefees as f
from rules import crsi_exit,template
from core import Broker
import test_reserve

class Costs(unittest.TestCase):
    def setUp(self):
        self.k='ETH_USDT'
        self.b=dict(c=template(13),unit=.001,pos=dict(qty=.283,d=-1,entry=1545.61),
            leg=dict(order='123',wantedFilled='-283',limit='1545.61'))
        self.trades=[dict(id=1,contract=self.k,order_id='123',size='-283',price='1545.61',fee='0.087481526',point_fee='0',role='maker')]
        self.r=dict(maker_fee='0.0002',taker_fee='0.0005')
    def api(self,path,**kw):
        self.assertEqual(kw['contract'],self.k)
        if path=='/fee':return {self.k:self.r}
        self.assertEqual(path,'/my_trades')
        return [x for x in self.trades if x['order_id']==kw['order']]
    def calc(self):
        r=f.load(self.api,f.identity(self.k,self.b['leg']),.001)
        return f.estimate(self.b,1543.39,r)
    def test_eth(self):
        cost,info=self.calc()
        self.assertIn('체결 내역',info);self.assertIn('0.0500%',info)
        self.assertAlmostEqual(float(cost),.2131939465,places=10)
        self.assertTrue(crsi_exit(self.b['c'],self.b['pos'],23.51,1543.39,net=cost))
        self.assertFalse(crsi_exit(self.b['c'],self.b['pos'],31,1543.39,net=cost))
    def test_vip(self):
        self.r['taker_fee']='0.00025'
        self.assertIn('0.0250%',self.calc()[1])
    def test_zero(self):
        self.r['taker_fee']='0';self.trades[0]['fee']='0'
        self.assertIn('0.0000%',self.calc()[1])
    def test_split(self):
        self.b['leg'].update(added='283',addOrder='456',wantedFilled='-566')
        self.b['pos'].update(qty=.566,entry=1546.61)
        self.trades.extend([dict(self.trades[0],id=i,size=q,price='1547.61',order_id='456',fee=fee,role=role)
            for i,q,fee,role in [(2,'-200','.06','maker'),(3,'-83','.064','taker')]])
        cost,info=self.calc();self.assertIn('체결 내역',info)
        self.assertAlmostEqual(float(cost),3.22*.566-.087481526-.124-1543.39*.566*.00075)
        self.trades.pop();self.assertIn('일부 추정',self.calc()[1])
    def test_reject_incomplete(self):
        for changes in [dict(point_fee='1'),dict(gt_fee='1'),dict(fee='NaN'),dict(size='283'),dict(size='-1'),dict(close_size='1'),dict(fee_currency='BTC'),dict(order_id='999')]:
            with patch.dict(self.trades[0],changes):self.assertIn('요율 추정',self.calc()[1])
        self.trades*=2;self.assertIn('요율 추정',self.calc()[1])
    def test_invalid_rates(self):
        self.r['taker_fee']='NaN'
        self.assertIn('설정값',self.calc()[1])
    def test_missing(self):
        net,note=f.estimate(self.b,1543.39,{})
        self.assertAlmostEqual(float(net),-.1365750925)
        self.assertFalse(crsi_exit(self.b['c'],self.b['pos'],23.51,1543.39,net=net))
    def test_long(self):
        self.b['pos']['d']=1
        self.assertGreater(f.estimate(self.b,1550,{'first':D('0.015'),'taker':D('0.0003')})[0],0)
    def test_cache(self):
        cache=f.Cache()
        with patch('livefees.threading.Thread') as t:
            t.return_value.start.side_effect=lambda:t.call_args.kwargs['target']()
            cache.quote(self.api,self.k,self.b)
            self.assertIn('first',cache.quote(self.api,self.k,self.b))
            self.assertEqual(t.call_count,1)
            self.b['leg'].update(added='1',addOrder='456',wantedFilled='-284')
            self.assertNotIn('first',cache.quote(self.api,self.k,self.b))
            self.assertEqual(t.call_count,2)
class Race(unittest.TestCase):
    setUp=test_reserve.Reservations.setUp
    setup_order=test_reserve.Reservations.setup_order
    opened=test_reserve.Reservations.opened
    def test_stale_exit(self):
        h,l,a=self.opened()
        def matched(*args):
            l.update(addOrder='456',added='2',wantedFilled='5002');return True
        with patch.object(h,'current',side_effect=matched),patch.object(h,'flatten') as close:
            h.exit('CRSI 익절');close.assert_not_called()
            h.exit('시간 종료');close.assert_called_once()
