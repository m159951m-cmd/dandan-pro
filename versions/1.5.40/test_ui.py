"""Run in a fresh Python process. Offscreen, public time series from disk only."""
import os,tempfile,time,unittest
from unittest.mock import patch
os.environ['QT_QPA_PLATFORM']='offscreen' if os.name!='nt' else 'windows'
from gui import *
class WindowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app=QApplication.instance() or QApplication([]);cls.app.setStyleSheet(css)
    def pump(self,cond):
        for j in range(300):
            self.app.processEvents()
            if cond():return
            time.sleep(.01)
        self.fail('GUI timed out')
    def test_split_reset(self):
        c=template();c.update(splitEntry=True,lev=15,cap=100)
        d=Edit(c);d.reset();d.doneEdit()
        self.assertTrue(d.c['splitEntry'])
        self.assertIn('750.00 + 2차 750.00',entry_plan(dict(c=d.c),{}))
    def test_profit_button(self):
        d=Edit(template(13));self.assertIn("지정가",d.tpButton.text())
        d.tpButton.click();d.reset();d.doneEdit()
        self.assertFalse(d.c.get('marketTP'))
        e=Edit(dict(d.c,marketTP=True));self.assertIn('지정가',e.tpButton.text())
        self.assertFalse(e.tpButton.isEnabled())
        e.tpButton.click();e.doneEdit();self.assertFalse(e.c.get('marketTP'))
    def test_editor(self):
        for i in range(len(names)):
            c=template(i);d=Edit(c);d.doneEdit();self.assertEqual(d.c,c)
    def test_bot_win_column(self):
        with tempfile.TemporaryDirectory() as tmp,patch('core.HOME',Path(tmp)):
            d=Desk('paper');self.pump(lambda:d.ok)
            try:
                d.showPage(1)
                i=configbook(d.data,template())
                d.refresh()
                self.assertEqual([d.table.horizontalHeaderItem(j).text() for j in (8,9,10)],['누적 %','승률','종료'])
                self.assertEqual(d.table.item(0,9).text(),'—')
                d.bots[i]['hist']=[dict(net=x,end=now(),d=1) for x in (1,-1)]
                j=configbook(d.data,dict(template(),lev=7),i)
                d.bots[j]['hist']=[dict(net=0,end=now(),d=1)]
                d.refresh()
                self.assertEqual(d.table.item(0,9).text(),'33.3%')
                self.assertEqual(d.table.item(0,10).text(),'3')
            finally:d.close();self.pump(lambda:d.done)
    def test_pages(self):
        with tempfile.TemporaryDirectory() as tmp,patch('core.HOME',Path(tmp)):
            d=Desk('paper');d.show();self.pump(lambda:d.ok)
            try:
                d.worker.send('new',template(),None);self.pump(lambda:bool(d.bots))
                for i in range(8):d.showPage(i);self.app.processEvents()
                d.showPage(6);d.test.go.click();self.pump(lambda:d.test.go.isEnabled())
                self.assertEqual(d.test.table.rowCount(),21);self.assertTrue(d.test.stats[1].text().endswith('%'))
            finally:d.close();self.pump(lambda:d.done)
    def test_all_samples(self):
        for coin in ('BTC','ETH'):
            for tf,step in intervals.items():
                rows,t=history(None,dict(template(),coin=coin,tf=tf),0,None)
                self.assertEqual(rows[-1][0]+step-t,(6 if tf=='1m' else 7)*86400)
if __name__=='__main__':unittest.main()

class SplitForm(unittest.TestCase):
    def test_option(self):
        app=QApplication.instance() or QApplication([])
        for i in range(len(names)):
            c=template(i);d=Edit(c)
            boxes=[w for w in d.findChildren(QCheckBox) if '2분할 진입' in w.text()]
            if is_patrick(c):self.assertFalse(boxes);continue
            self.assertEqual(len(boxes),1)
            boxes[0].setChecked(True);d.doneEdit();self.assertTrue(d.c['splitEntry'])
            reopened=Edit(d.c);self.assertTrue(reopened.fields['splitEntry']())
