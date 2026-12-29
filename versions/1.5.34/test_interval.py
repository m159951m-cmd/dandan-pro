import unittest
from unittest.mock import patch
import test_pro
from core import template,valid,intervals,configbook,history,simulate
class Interval(unittest.TestCase):
    setUp=test_pro.Tests.setUp
    def test_edit(self):
        from gui import QApplication,Edit
        app=QApplication.instance() or QApplication([])
        self.assertEqual(template(13)['tf'],'3m')
        for tf in intervals:
            with self.subTest(tf=tf):
                editor=Edit(template(13))
                self.assertTrue(editor.timeframe.isEnabled())
                editor.timeframe.setCurrentText(tf);editor.doneEdit()
                self.assertEqual(editor.c['tf'],tf)
                reopened=Edit(editor.c);self.assertEqual(reopened.fields['tf'](),tf)
    def test_invalid(self):
        with self.assertRaises(RuntimeError):valid(dict(template(13),tf='2m'))
    def test_history(self):
        for tf,step in intervals.items():
            c=dict(template(13),tf=tf)
            rows,t=history(None,c,0,None)
            self.assertEqual(rows[1][0]-rows[0][0],step)
            self.assertTrue(all(r['start']%step==0 for r in simulate(c,rows,t)))
    def run_tf(self,tf):
        step=intervals[tf];base=1800000000
        clock=[base+step-20]
        self.w.command('stop',[self.i]);self.api.behavior='unfilled'
        def fake(path,*args,**kw):
            if path=='/candlesticks':
                self.assertEqual(kw['interval'],tf)
                cut=clock[0]//step*step
                return [dict(t=cut-(500-j)*step,o=101,h=101,l=101,c=101,v=1) for j in range(500)]
            return self.api(path,*args,**kw)
        self.w.api=fake
        i=configbook(self.w.data,dict(template(13),tf=tf));b=self.w.bots[i]
        with patch('core.now',side_effect=lambda:clock[0]),patch.object(self.w.cancel,'wait',return_value=True):
            self.w.command('start',[i])
            for off,count in [(-20,1),(-6,1),(8,2)]:
                clock[0]=base+step+off;self.w.cycle(b)
                self.assertEqual(self.api.count,count)
                self.assertEqual(b['attemptCut'],clock[0]//step*step)
for tf in intervals:
    setattr(Interval,'test_live_mock_'+tf,lambda self,k=tf:self.run_tf(k))
