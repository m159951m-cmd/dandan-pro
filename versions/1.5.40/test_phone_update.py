import hashlib, io, json, tempfile, unittest, zipfile, sys, subprocess
from pathlib import Path
from unittest.mock import patch
import phone_update as u

class TestAuto(unittest.TestCase):
    def setUp(self):
        d=tempfile.TemporaryDirectory();self.addCleanup(d.cleanup)
        self.root=Path(d.name)
        self.exe=self.root/'DandanHome.pyz'
        self.exe.write_bytes(b'old')
        (self.root/'auto.enabled').touch()
        data=io.BytesIO()
        with zipfile.ZipFile(data,'w') as z:
            for n in ['core.py','phone_update.py','galaxy_home.py','dandan.png']:z.writestr(n,'')
            z.writestr('__main__.py','print("1.5.41")')
        self.data=data.getvalue()
        self.a=dict(name='DandanHome1541.pyz',size=len(self.data),state='uploaded',digest='sha256:'+hashlib.sha256(self.data).hexdigest(),
            browser_download_url='https://github.com/'+u.REPO+'/releases/download/v1.5.41/DandanHome1541.pyz')
        self.r=dict(draft=False,prerelease=False,tag_name='v1.5.41',assets=[self.a])
    def fetch(self,url,limit):
        if url==u.LATEST:return json.dumps(self.r).encode()
        self.assertEqual(url,self.a['browser_download_url']);return self.data
    def test_stage(self):
        p=self.root/'test.pyz'
        with patch.object(u,'fetch',self.fetch):u.stage(p)
        self.assertEqual(p.read_bytes(),self.data)
    def test_fail_closed(self):
        with patch.object(u,'fetch',self.fetch):
            for k,v in [('digest','sha256:'+'0'*64),('size',100),('browser_download_url','https://other.example/')]:
                with patch.dict(self.a,{k:v}),self.assertRaises(ValueError):u.available()
            for k in ('draft','prerelease'):
                with patch.dict(self.r,{k:True}),self.assertRaises(ValueError):u.available()
            self.r['tag_name']='v1.5.39'
            self.assertIsNone(u.available())
    def test_skip(self):
        f=self.root/'live-9.json'
        with patch.object(subprocess,'run') as run:
            for state in [dict(desktopOwner='pc'),dict(bots={'x':{'leg':{'phase':'active'}}}),dict(bots={'x':{'run':True}})]:
                f.write_text(json.dumps(state));u.update(self.root,self.exe)
            f.unlink();(self.root/'auto.enabled').unlink()
            u.update(self.root,self.exe);run.assert_not_called()
    def test_rollback(self):
        def stage(cmd,**kw):
            Path(cmd[-1]).write_bytes(self.data)
            return subprocess.CompletedProcess(cmd,0,stdout=b'1.5.41')
        with patch.object(subprocess,'run',stage),patch.object(u.os,'execv',side_effect=OSError) as ex:
            u.update(self.root,self.exe);ex.assert_called_once()
        self.assertEqual(self.exe.read_bytes(),b'old')
        self.assertEqual((self.root/'DandanHome.previous.pyz').read_bytes(),b'old')
    def test_offline(self):
        with patch.object(subprocess,'run',side_effect=subprocess.TimeoutExpired([],15)):
            u.update(self.root,self.exe)
        self.assertEqual(self.exe.read_bytes(),b'old')
