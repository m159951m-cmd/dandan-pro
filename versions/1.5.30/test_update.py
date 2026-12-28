import unittest,io,hashlib,tempfile,zipfile,json
from unittest.mock import patch
from pathlib import Path
import updates as u
from core import diagnosis,GateFailure
class UpdateTests(unittest.TestCase):
    def test_diagnosis(self):
        calls=[]
        def api(path,method='GET',**args):
            calls.append((path,method))
            if path=='/accounts':return dict(total='269.10',position_mode='dual')
            raise GateFailure('HTTP 403 FORBIDDEN')
        d=diagnosis(api,'BTC_USDT')
        self.assertIn('모드 성공',d);self.assertIn('403',d);self.assertNotIn('269.10',d)
        self.assertEqual(calls,[('/accounts','GET'),('/dual_comp/positions/BTC_USDT','GET')])
    def test_repo(self):
        self.assertEqual(u.repo_name('https://github.com/user/app/'),'user/app')
        for v in ['http://test/repo','../../test','https://github.com/x/y?key=1']:
            with self.assertRaises(RuntimeError):u.repo_name(v)
    def test_update(self):
        blob=io.BytesIO()
        with zipfile.ZipFile(blob,'w') as z:
            for n in ['Dandan.exe','Dandan-Testnet.exe','runtime/pythonw.exe','gui.py','updates.py']:z.writestr(n,b'dummy')
        raw=blob.getvalue()
        doc=dict(tag_name='v1.6.0',assets=[dict(name='Dandan_PRO_1.6.0_Win64.zip',size=len(raw),digest='sha256:'+hashlib.sha256(raw).hexdigest())])
        with tempfile.TemporaryDirectory() as d,patch('updates.fetch',side_effect=[io.BytesIO(json.dumps(doc).encode()),io.BytesIO(raw)]):
            r=u.check_release('owner/project')
            self.assertTrue((u.install(r,Path(d))/'Dandan.exe').exists())
    def test_reject(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'test.zip'
            with zipfile.ZipFile(p,'w') as z:z.writestr('../bad','data')
            for h in ['0'*64,hashlib.sha256(p.read_bytes()).hexdigest()]:
                with self.assertRaises(RuntimeError):u.unpack(p,Path(d)/'out',h)
            self.assertFalse((Path(d)/'bad').exists())

class ShortcutTests(unittest.TestCase):
    def test_missing(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertIn('실패',u.shortcut_status(tmp,u.VERSION))
    def test_status(self):
        with patch.object(u,'desktop_link',side_effect=OSError()):
            self.assertIn('실패',u.shortcut_status('.',u.VERSION))
