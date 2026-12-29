import unittest
import equity
from rules import day
class Equity(unittest.TestCase):
    def test_midnight(self):
        data={'bots':{'a':{'hist':[{'end':53999,'net':6},{'end':54000,'net':2}]}}}
        for t,x in [(53999,100),(54000,103),(54005,105)]:
            equity.record(data,dict(total=x,unrealised_pnl='-1'),t)
        v=equity.stats(data,[dict(end=54001,net=-.5)],54005)
        self.assertEqual((v['today'],v['value'],v['delta'],v['change']),(1.5,104,2,5))
        self.assertEqual(len(v['points']),2)
        self.assertNotIn('delta',equity.stats(data,[],140405))
    def test_gap(self):
        data={'bots':{}}
        equity.record(data,{'total':'12'},1)
        equity.record(data,{'total':'inf','unrealised_pnl':0},2)
        self.assertNotIn('value',equity.stats(data,[],3))
