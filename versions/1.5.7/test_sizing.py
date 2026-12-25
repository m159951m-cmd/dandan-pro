import unittest
from bot import qty,D
from rules import size,template
class Sizing(unittest.TestCase):
    def test_margin(self):
        m=dict(quanto_multiplier='0.001',order_size_min=1,order_size_max=1000000)
        self.assertEqual(qty(m,D(200),D(300),D(100),D(1),10),D(20000))
        self.assertEqual(qty(m,D(200),D(200),D(100),D(1),10),D(20000))
        with self.assertRaises(RuntimeError):qty(m,D(200),D(199),D(100),D(1),10)
    def test_backtest(self):
        c=template();c.update(cap=200,lev=10,compound=False)
        self.assertEqual(size(c,0),2000)
