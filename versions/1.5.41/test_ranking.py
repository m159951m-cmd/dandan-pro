import unittest
from core import ranking_groups
class Ranking(unittest.TestCase):
    def test_versions(self):
        bots={'a':dict(group='g',v=1,archive=True,hist=[1]),'b':dict(group='g',v=2,archive=False,hist=[2]),'c':dict(group='h',v=1,archive=False,hist=[])}
        groups=ranking_groups(bots)
        self.assertEqual([[i for i,b in g] for g in groups],[['a','b'],['c']])
    def test_legacy(self):
        self.assertEqual(ranking_groups({'x':dict(v=1,archive=False,hist=[])} )[0][0][0],'x')
