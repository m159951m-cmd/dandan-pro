"""Termux launcher. No API credentials or browser URLs written to the shortcut."""
import os, stat, time, shutil, subprocess, tempfile, re, zipfile
from pathlib import Path
from http.server import HTTPServer

TITLE='단단 PRO'
SCRIPT=b'''#!/data/data/com.termux/files/usr/bin/bash
exec /data/data/com.termux/files/usr/bin/python -I "$HOME/.dandan/DandanHome.pyz"
'''

def private_write(path,data,mode):
    with tempfile.NamedTemporaryFile(dir=path.parent,delete=False) as tmp:
        tmp.write(data)
    try:
        os.chmod(tmp.name,mode)
        os.replace(tmp.name,path)
    finally:
        Path(tmp.name).unlink(missing_ok=True)

def install(source,home):
    root=home/'.dandan'
    shortcuts=home/'.shortcuts'
    dynamic=home/'.termux/widget/dynamic_shortcuts'
    icons=shortcuts/'icons'
    for folder in (root,shortcuts,icons,dynamic):
        folder.mkdir(mode=0o700,exist_ok=True,parents=True)
        if not folder.resolve().is_relative_to(home.resolve()):raise ValueError('외부 폴더 확인 필요')
    with zipfile.ZipFile(source) as z:
        if z.testzip():raise ValueError('다운로드 파일 손상')
        icon=z.read('dandan.png')
    for folder in (shortcuts,dynamic):
        f=folder/TITLE
        if f.exists() and f.read_bytes()!=SCRIPT:raise ValueError('같은 이름의 다른 바로가기가 있습니다.')
    private_write(root/'DandanHome.pyz',source.read_bytes(),0o600)
    private_write(icons/(TITLE+'.png'),icon,0o600)
    for folder in (shortcuts,dynamic):
        private_write(folder/TITLE,SCRIPT,0o700)
    print('아이콘 준비 완료 · Termux:Widget에서 단단 PRO를 선택하세요. 기존 앱이 실행 중이면 정상 종료 후 사용하세요.')

def open_panel(url):
    if not re.fullmatch(r'http://127\.0\.0\.1:[0-9]{1,5}/#[a-zA-Z0-9_-]{43}',url):
        raise ValueError('관리 화면 주소 확인 실패')
    opener=shutil.which('termux-open-url')
    if opener:
        try:
            if not subprocess.run([opener,url],timeout=8,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL).returncode:
                return True
        except (OSError,subprocess.TimeoutExpired):pass
    print('브라우저를 열지 못했습니다. Termux에서 termux-open-url을 확인하세요.')
    return False

def reopen(root):
    try:
        fd=os.open(root/'home.pipe',os.O_RDONLY|os.O_NONBLOCK|os.O_NOFOLLOW)
        try:
            if not stat.S_ISFIFO(os.fstat(fd).st_mode):raise OSError()
            for _ in range(80):
                try:raw=os.read(fd,180)
                except BlockingIOError:raw=b''
                if raw:break
                time.sleep(.05)
            else:raise TimeoutError()
        finally:os.close(fd)
        url=raw.decode('ascii')
    except (OSError,UnicodeError):
        print('기존 단단이 실행 중입니다. 로그인 중이면 기존 창을 확인하세요. 이전 버전은 정상 종료 후 아이콘을 눌러주세요.')
        return False
    return open_panel(url)

class PanelServer(HTTPServer):
    launcher=None
    def enable_launcher(self,root):
        path=root/'home.pipe'
        path.unlink(missing_ok=True)
        os.mkfifo(path,0o600)
        self.launcher=path
    def service_actions(self):
        # Write only while a shortcut is reading. A FIFO never stores data on disk.
        if not self.launcher:return
        try:
            fd=os.open(self.launcher,os.O_WRONLY|os.O_NONBLOCK|os.O_NOFOLLOW)
            try:
                if stat.S_ISFIFO(os.fstat(fd).st_mode):
                    os.write(fd,('http://'+self.host+'/#'+self.panel.auth).encode('ascii'))
            finally:os.close(fd)
        except OSError:pass
    def server_close(self):
        if self.launcher:
            self.launcher.unlink(missing_ok=True)
            self.launcher=None
        super().server_close()
