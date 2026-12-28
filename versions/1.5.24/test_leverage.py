import unittest
from core import valid,template,names,size
import test_pro
class Leverage(unittest.TestCase):
    setUp=test_pro.Tests.setUp
    enter=test_pro.Tests.enter
    def test_range(self):
        for k in range(len(names)):
            for lev in (1,5,10,11,15,20):valid(dict(template(k),lev=lev))
        for lev in (0,21,1.5,True):
            with self.assertRaises(RuntimeError):valid(dict(template(),lev=lev))
        with self.assertRaises(RuntimeError):valid(dict(template(),lev=20,sl=4))
    def test_limit(self):
        self.c['lev']=20
        with self.assertRaisesRegex(RuntimeError,'거래소 허용'):self.enter()
        self.assertEqual(self.api.count,0)
    def test_split(self):
        self.api.m['leverage_max']='20'
        for p in self.api.p.values():p['leverage']='20'
        self.c.update(lev=20,splitEntry=True)
        self.assertEqual(size(self.c,0),1000)
        self.enter()
        self.assertEqual(float(self.b['leg']['n']),5000)
        self.assertEqual(float(self.b['leg']['second']),5000)
    def test_form(self):
        from gui import QApplication,Edit
        app=QApplication.instance() or QApplication([])
        for k in (0,6,13):
            editor=Edit(dict(template(k),lev=20));editor.doneEdit()
            self.assertEqual(editor.c['lev'],20)
