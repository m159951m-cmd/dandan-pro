"""Opt-in cold start updates, before credentials or account access."""
import hashlib, io, json, os, re, subprocess, sys, tempfile, zipfile
from pathlib import Path
from urllib import request,parse
from galaxy_home import private_write

VERSION='1.5.41'
REPO='m159951m-cmd/dandan-pro'
LATEST='https://api.github.com/repos/'+REPO+'/releases/latest'
MAX=4*1024*1024

def check(ok):
    if not ok:raise ValueError('업데이트 검증 실패')

class Assets(request.HTTPRedirectHandler):
    def redirect_request(self,req,fp,code,msg,headers,newurl):
        u=parse.urlsplit(newurl)
        check(req.full_url!=LATEST and u.scheme=='https' and u.netloc in
              ('release-assets.githubusercontent.com','objects.githubusercontent.com','github-releases.githubusercontent.com'))
        return super().redirect_request(req,fp,code,msg,headers,newurl)

def fetch(url,limit):
    op=request.build_opener(Assets)
    with op.open(request.Request(url,headers={'User-Agent':'DandanGalaxy/'+VERSION}),timeout=4) as f:
        check(f.status==200)
        data=f.read(limit+1)
        check(len(data)<=limit)
        return data

def available():
    r=json.loads(fetch(LATEST,1024*1024))
    tag=r['tag_name']
    check(r['draft'] is False and r['prerelease'] is False and re.fullmatch(r'v[0-9]{1,3}\.[0-9]{1,3}\.[0-9]{1,4}',tag))
    version=tag[1:]
    if tuple(map(int,version.split('.')))<=tuple(map(int,VERSION.split('.'))):return None
    name='DandanHome'+version.replace('.','')+'.pyz'
    url='https://github.com/'+REPO+'/releases/download/'+tag+'/'+name
    a,=[x for x in r['assets'] if x['name']==name]
    check(a['state']=='uploaded' and a['browser_download_url']==url and 0<a['size']<=MAX
          and re.fullmatch('sha256:[0-9a-f]{64}',a['digest']))
    data=fetch(url,a['size'])
    check(len(data)==a['size'] and 'sha256:'+hashlib.sha256(data).hexdigest()==a['digest'])
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        names=z.namelist()
        check(len(set(names))==len(names)<=80 and all(re.fullmatch('[a-zA-Z_0-9]+[.]py|dandan[.]png',n) for n in names))
        check({'__main__.py','core.py','galaxy_home.py','phone_update.py','dandan.png'}<=set(names))
        check(sum(x.file_size for x in z.infolist())<=MAX and z.testzip() is None)
        for n in names:
            if n.endswith('.py'):compile(z.read(n),n,'exec')
    return version,data

def idle(root):
    for pattern in ('live-*.json','testnet-*.json'):
        for f in root.glob(pattern):
            if not re.fullmatch(r'(live|testnet)-[0-9]+\.json',f.name):continue
            state=json.loads(f.read_text(encoding='utf8'))
            if state.get('desktopOwner') or any(any(b.get(k) for k in ('run','pos','leg','closePending'))
                                                for b in state['bots'].values()):return False
    return True

def stage(path):
    item=available()
    if not item:return
    version,data=item
    private_write(path,data,0o600)
    out=subprocess.run([sys.executable,'-I',str(path),'--self-test'],stdin=subprocess.DEVNULL,
                       capture_output=True,timeout=5,check=True)
    check(out.stdout.strip()==version.encode())
    print(version,flush=True)

def update(root,exe):
    if exe!=root/'DandanHome.pyz' or not (root/'auto.enabled').is_file():return
    try:
        if not idle(root):
            print('운영·보유·인계 기록이 있어 업데이트 보류');return
        print('모바일 업데이트 확인 중',flush=True)
        with tempfile.TemporaryDirectory(dir=root) as d:
            path=Path(d)/'candidate.pyz'
            result=subprocess.run([sys.executable,'-I',str(exe),'--stage',str(path)],
                stdin=subprocess.DEVNULL,capture_output=True,timeout=15,check=True)
            if not result.stdout.strip():return
            check(re.fullmatch(rb'[0-9]+\.[0-9]+\.[0-9]+',result.stdout.strip()) and idle(root))
            old=exe.read_bytes()
            private_write(root/'DandanHome.previous.pyz',old,0o600)
            os.replace(path,exe)
            try:os.execv(sys.executable,[sys.executable,'-I',str(exe),'--updated'])
            except OSError:
                private_write(exe,old,0o600)
                raise
    except Exception:
        print('업데이트 확인 실패 · 설치된 버전으로 계속합니다.')
