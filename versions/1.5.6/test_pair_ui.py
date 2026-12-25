"""No actual network, file writes or orders."""
import os,unittest
from unittest.mock import Mock,patch
os.environ.setdefault('QT_QPA_PLATFORM','offscreen' if os.name!='nt' else 'windows')
from gui import QApplication,QWidget,QLabel,QTimer,QLineEdit,QPushButton,Qt,Desk,css
from PySide6.QtTest import QTest
class PairDialog(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
    cls.app=QApplication.instance() or QApplication([]);cls.app.setStyleSheet(css)
 def submit(self,value,key,paired):
    d=QWidget();d.ok=True;d.worker=Mock();d.worker.relay.rec={'site':'dandan-pro'} if paired else None
    d.env=QLabel('모의');d.mobileText=QLabel()
    def enter():
        w=self.app.activeModalWidget()
        f=w.findChildren(QLineEdit)[-1];f.setFocus();f.setText(value)
        buttons={b.text():b for b in w.findChildren(QPushButton)}
        self.enabled=buttons['연결 해제'].isEnabled() and buttons['연결 해제'].isVisible()
        if key:QTest.keyClick(f,key)
        else:buttons['연결'].click()
        if w.isVisible():w.reject()
    with patch('gui.confirm',return_value=True) as ask:
        timer=QTimer(d);timer.setSingleShot(True);timer.timeout.connect(enter);timer.start(10)
        guard=QTimer(d);guard.setSingleShot(True);guard.timeout.connect(lambda:self.app.activeModalWidget().reject());guard.start(1200)
        Desk.pairPhone(d);guard.stop()
    self.assertFalse(self.enabled)
    return ask,d.worker.relay.configure
 def test_pair(self):
    for linked in [False,True]:
        for key in [Qt.Key_Return,Qt.Key_Enter,None]:
            ask,send=self.submit('1234-ABcd 5678-abCD',key,linked)
            self.assertEqual(ask.call_args.args[0],'전송 승인')
            send.assert_called_once_with('pair','dandan-pro','1234ABCD5678ABCD')
 def test_incomplete(self):
    for value in ['123','abcdZZZZabcdZZZZ',' ']:
        ask,send=self.submit(value,Qt.Key_Return,True)
        ask.assert_not_called();send.assert_not_called()
