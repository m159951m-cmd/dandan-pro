import unittest
from unittest.mock import patch
from core import *
class Start(unittest.TestCase):
    def run_case(self,d,enabled=True,split=False):
        w=Worker('paper');w.ok=True
        c=dict(template(),onStart=enabled,splitEntry=split)
        i=configbook(w.data,c);b=w.bots[i]
        base=1800000000
        def api(path,**kw):
            if path.startswith('/contracts'):return dict(last_price=100,mark_price=100)
            return [dict(t=base-(500-j)*300,o=100,l=90,h=110,c=100+d*(499-j)*.01,v=30) for j in range(500)]
        w.api=api
        with patch('core.now',return_value=base+150):
            w.command('start',[i]);w.cycle(b)
            if enabled:
                self.assertEqual(b['pos']['d'],d)
                self.assertEqual(b['pos']['qty'],1.25 if split else 2.5)
                b.pop('pos');w.command('stop',[i]);w.command('start',[i]);w.cycle(b)
            self.assertNotIn('pos',b)
    def test_long(self):self.run_case(1)
    def test_short(self):self.run_case(-1)
    def test_off(self):self.run_case(1,False)
    def test_split(self):self.run_case(1,True,True)
