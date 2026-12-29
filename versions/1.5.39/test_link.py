import unittest,io
from unittest.mock import patch,MagicMock
from bot import Gate,GateFailure,check_ipv4
from core import Worker
class LinkTests(unittest.TestCase):
    def setUp(self):
        self.g=Gate('live','test','dummy');self.g.direct=True
        self.g.http=MagicMock()
    @patch('bot.web.HTTPSConnection')
    def test_same(self,h):
        r=h.return_value.getresponse.return_value;r.status=200;r.read.return_value=b'[]'
        for path in ['/accounts','/orders']:self.g(path)
        self.assertEqual(h.call_count,1)
        self.assertEqual(h.return_value.request.call_count,2)
    @patch('bot.web.HTTPSConnection')
    def test_reject(self,h):
        r=h.return_value.getresponse.return_value;r.status=403;r.headers={};r.read.return_value=b'{"label":"FORBIDDEN"}'
        with self.assertRaisesRegex(GateFailure,'403 FORBIDDEN'):self.g('/orders')
        self.g.http.open.assert_not_called()
        h.return_value.close.assert_called_once()
    @patch('bot.web.HTTPSConnection')
    def test_write_once(self,h):
        self.g.http.open.side_effect=ConnectionResetError()
        with self.assertRaises(ConnectionResetError):self.g('/orders','POST',body={'price':'100'})
        self.g.http.open.assert_called_once();h.assert_not_called()
    @patch('bot.request.build_opener')
    def test_ip(self,o):
        o.return_value.open.return_value=io.BytesIO(b'127.0.0.1')
        with self.assertRaises(ValueError):check_ipv4()
        o.return_value.open.return_value=io.BytesIO(b'1.1.1.1')
        self.assertEqual(check_ipv4(),'1.1.1.1')
    def test_auto(self):
        w=MagicMock();w.ok=True;w.real=True;w.bots={'a':{'run':True}}
        Worker.command(w,'probe','BTC_USDT',True);w.api.assert_not_called()
        w.bots={};w.api.side_effect=GateFailure('HTTP 403 FORBIDDEN')
        Worker.command(w,'probe','BTC_USDT',True);w.api.assert_called_once_with('/accounts')
        self.assertIn('403',w.posted.emit.call_args.args[0][1])
