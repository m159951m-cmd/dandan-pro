import unittest
from split_plan import plan,D
class SplitTests(unittest.TestCase):
    def test_long(self):
        p=plan(10,1,100,'.01',1,99,5)
        self.assertEqual(p['average'],D('99.5'))
        self.assertEqual(p['stop'],D('98.505'))
    def test_short(self):
        p=plan(10,1,100,'.01',-1,101,5)
        self.assertEqual(p['average'],D('100.5'))
        self.assertEqual(p['stop'],D('101.505'))
    def test_round(self):
        p=plan(5,1,100,'.01',1)
        self.assertEqual((p['first'],p['remaining']),(2,3))
        with self.assertRaises(ValueError):plan(1,1,100,'.01',1)
    def test_overfill(self):
        with self.assertRaises(ValueError):plan(10,1,100,'.01',1,99,6)
