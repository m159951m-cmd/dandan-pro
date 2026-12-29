import os,unittest,tempfile,time
from pathlib import Path
from unittest.mock import patch
os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
from gui import QApplication,Desk,ui,configbook,template
class Design(unittest.TestCase):
    def test_modes(self):
        app=QApplication.instance() or QApplication([])
        with tempfile.TemporaryDirectory() as tmp,patch('core.HOME',Path(tmp)),patch.object(ui,'settings'):
            d=Desk('paper');d.show()
            try:
                for _ in range(80):
                    app.processEvents()
                    if d.ok:break
                    time.sleep(.01)
                self.assertTrue(d.ok)
                i=configbook(d.data,dict(template(13),cap=100))
                d.refresh()
                self.assertEqual(d.allocation.values,{'BTC':100})
                for size in ((1024,680),(1350,860)):
                    d.resize(*size);d.switchTheme()
                    for page in range(8):
                        d.showPage(page);app.processEvents()
                        self.assertFalse(d.grab().isNull())
                    d.showPage(1)
                    self.assertEqual(d.metrics[0].text(),'BTC  3m')
                    self.assertEqual(d.metrics[-1].text(),'—')
                    self.assertFalse(d.bots[i]['run'])
            finally:
                d.close()
                for _ in range(80):
                    app.processEvents()
                    if d.done:break
                    time.sleep(.01)
