import fcntl,os,secrets,subprocess,sys,tempfile,threading,unittest,zipfile
from types import SimpleNamespace
from pathlib import Path
from unittest.mock import patch
import galaxy_home as gh
from http.server import BaseHTTPRequestHandler

class Home(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory();self.addCleanup(temp.cleanup)
        self.home=Path(temp.name);self.root=self.home/'.dandan'
        self.root.mkdir()
        self.src=self.home/'DandanHome.pyz'
        with zipfile.ZipFile(self.src,'w') as z:z.writestr('dandan.png',b'example')
    def test_install_twice(self):
        for i in range(2):gh.install(self.src,self.home)
        for parent in ['.shortcuts','.termux/widget/dynamic_shortcuts']:
            f=self.home/parent/gh.TITLE
            self.assertEqual(f.read_bytes(),gh.SCRIPT)
            self.assertEqual(f.stat().st_mode&0o777,0o700)
        self.assertEqual((self.root/self.src.name).read_bytes(),self.src.read_bytes())
    def test_collision(self):
        f=self.home/'.shortcuts'/gh.TITLE;f.parent.mkdir();f.write_text('other')
        with self.assertRaises(ValueError):gh.install(self.src,self.home)
        self.assertEqual(f.read_text(),'other')
    def test_old_runner(self):
        with patch('galaxy_home.open_panel') as op:
            self.assertFalse(gh.reopen(self.root));op.assert_not_called()
    def test_local_only(self):
        for url in ('http://example.org/','http://127.0.0.1:9999/#bad'):
            with self.assertRaises(ValueError):gh.open_panel(url)
    def test_relaunch(self):
        for n in range(2):
            with gh.PanelServer(('127.0.0.1',0),BaseHTTPRequestHandler) as s:
                s.host='127.0.0.1:'+str(s.server_port)
                s.panel=SimpleNamespace(auth=secrets.token_urlsafe(32))
                s.enable_launcher(self.root)
                self.assertEqual((self.root/'home.pipe').stat().st_mode&0o777,0o600)
                t=threading.Thread(target=s.serve_forever,args=(.15,),daemon=True);t.start()
                try:
                    with patch('galaxy_home.open_panel',return_value=True) as op:
                        self.assertTrue(gh.reopen(self.root))
                        op.assert_called_once_with('http://'+s.host+'/#'+s.panel.auth)
                    archive=os.getenv('TEST_HOME_ARCHIVE')
                    if archive:
                        exe=self.home/'termux-open-url'
                        exe.write_text('#!/bin/sh\nprintf %s "$1" > "$HOME/result"\n');exe.chmod(0o700)
                        with open(self.root/'runner.lock','a') as lock:
                            fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
                            r=subprocess.run([sys.executable,'-I',archive],env=dict(os.environ,HOME=str(self.home),PATH=str(self.home)+':'+os.environ['PATH']),capture_output=True,timeout=8)
                            self.assertEqual(r.returncode,0)
                            self.assertEqual((self.home/'result').read_text(),'http://'+s.host+'/#'+s.panel.auth)
                            self.assertNotIn(s.panel.auth.encode(),r.stdout+r.stderr)
                finally:s.shutdown();t.join()
            self.assertFalse((self.root/'home.pipe').exists())
