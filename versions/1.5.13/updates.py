"""Explicit GitHub Releases installation. No GitHub credentials or Gate session."""
import hashlib, json, os, re, tempfile, stat, zipfile
from pathlib import Path
from urllib import request,parse,error
VERSION='1.5.13'
DEFAULT_REPO='m159951m-cmd/dandan-pro'
def ensure(cond,msg):
    if not cond:raise RuntimeError(msg)
def repo_name(value):
    v=value.strip().removeprefix('https://github.com/').rstrip('/').removesuffix('.git')
    ensure(re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9-]{0,38}/[A-Za-z0-9_][A-Za-z0-9._-]{0,99}',v),'GitHub 공개 저장소 주소를 입력하세요. 예시  https://github.com/owner/project')
    return v
def version(tag):
    ensure(re.fullmatch(r'v?[0-9]{1,5}\.[0-9]{1,5}\.[0-9]{1,5}',tag),'릴리스 태그는 v1.2.0 형식이어야 합니다.')
    return tuple(map(int,tag.lstrip('v').split('.')))
class HTTPSOnly(request.HTTPRedirectHandler):
    def redirect_request(self,req,fp,code,msg,headers,newurl):
        p=parse.urlsplit(newurl)
        ensure(p.scheme=='https' and p.netloc in ('release-assets.githubusercontent.com','objects.githubusercontent.com','github.com','api.github.com'),'GitHub 외부 리디렉션 거부')
        return super().redirect_request(req,fp,code,msg,headers,newurl)
def fetch(url):
    req=request.Request(url,headers={'User-Agent':'Dandan-Pro/'+VERSION})
    return request.build_opener(HTTPSOnly).open(req,timeout=25)
def check_release(repo):
    repo=repo_name(repo)
    with fetch('https://api.github.com/repos/'+repo+'/releases/latest') as f:
        r=json.loads(f.read(2000000))
    tag=r['tag_name'];ver=version(tag)
    ensure(not r.get('prerelease') and not r.get('draft'),'정식 릴리스만 가능합니다.')
    if ver<=version(VERSION):return None
    name='Dandan_PRO_'+tag.lstrip('v')+'_Win64.zip'
    files=[x for x in r['assets'] if x['name']==name]
    ensure(len(files)==1,name+' 파일을 Releases에 첨부하세요.')
    item=files[0];digest=item.get('digest') or ''
    ensure(re.fullmatch('sha256:[0-9a-f]{64}',digest) and 0<item['size']<160000000,'GitHub SHA-256 또는 파일 크기 확인 실패')
    return (repo,tag,name,item['size'],digest[7:])
def unpack(path,out,sha):
    with path.open('rb') as f:ensure(hashlib.file_digest(f,'sha256').hexdigest()==sha,'다운로드 파일 SHA-256 불일치')
    with zipfile.ZipFile(path) as z:
        entries=z.infolist()
        ensure(len(entries)<5000 and sum(x.file_size for x in entries)<450000000,'압축 해제 용량 한도 초과')
        seen=set()
        for x in entries:
            n=x.filename.rstrip('/');parts=n.split('/')
            ensure(n.casefold() not in seen and not stat.S_ISLNK(x.external_attr>>16) and all(p and p not in ('.','..') and not p.endswith((' ','.')) and not re.search(r'[\\:*?"<>|\x00-\x1f]',p) and not re.fullmatch(r'(?i)(con|prn|aux|nul|com[0-9]|lpt[0-9])',p.split('.')[0]) for p in parts),'허용되지 않는 압축 경로')
            seen.add(n.casefold())
        for n in ['Dandan.exe','Dandan-Testnet.exe','runtime/pythonw.exe','gui.py','updates.py']:
            ensure(n in z.namelist(),'앱 구성 파일 누락')
        z.extractall(out)
def install(info,root):
    repo,tag,name,size,sha=info
    root.mkdir(parents=True,exist_ok=True)
    dest=root/(tag+'-'+sha[:10]);ensure(not dest.exists(),'이미 설치됨 · 버전 폴더를 확인하세요.')
    with tempfile.TemporaryDirectory(dir=root) as tmp:
        p=Path(tmp)/'app.zip';folder=Path(tmp)/'build'
        with fetch('https://github.com/'+repo_name(repo)+'/releases/download/'+tag+'/'+name) as f,p.open('wb') as w:
            while chunk:=f.read(262144):
                ensure(w.tell()+len(chunk)<=size,'다운로드 크기 초과');w.write(chunk)
        ensure(p.stat().st_size==size,'불완전한 다운로드')
        unpack(p,folder,sha);folder.rename(dest)
    return dest
def run_update(repo,root,info):
    try:
        if info:return ('installed',install(info,root))
        return ('release',check_release(repo))
    except error.HTTPError as e:return ('error',f'GitHub HTTP {e.code} · 공개 여부, 릴리스 또는 요청 제한을 확인하세요.')
    except RuntimeError as e:return ('error',str(e))
    except Exception:return ('error','GitHub 접속 또는 압축 검증 실패 · 기존 설치 유지')

def desktop_link(folder, tag, desktop=None):
    """Create or retarget only our shortcut. Never execute the target."""
    import subprocess
    root=Path(folder).resolve()
    ensure((root/'Dandan.exe').is_file() and (root/'gui.py').is_file() and (root/'runtime/pythonw.exe').is_file(),'설치 폴더 확인 필요')
    version(tag)
    env=dict(os.environ,DD_ROOT=str(root),DD_VERSION=tag.lstrip('v'),DD_DESKTOP=str(desktop or ''))
    script=r"""
$ErrorActionPreference='Stop'
$dir=$env:DD_DESKTOP
if (!$dir) { $dir=[Environment]::GetFolderPath('DesktopDirectory') }
if (!$dir -or !(Test-Path -LiteralPath $dir -PathType Container)) { exit 2 }
$name=([string][char]0xB2E8)+[char]0xB2E8+' PRO.lnk'
$link=Join-Path $dir $name
$exe=Join-Path $env:DD_ROOT 'Dandan.exe'
function Test-Target([string]$path) {
    if ($path -eq $exe) { return $true }
    if (!$path -or !(Test-Path -LiteralPath $path -PathType Leaf)) { return $false }
    return ((Get-Item -LiteralPath $path).FullName -eq (Get-Item -LiteralPath $exe).FullName)
}
$shell=New-Object -ComObject WScript.Shell
$exists=Test-Path -LiteralPath $link
if ($exists) {
    $old=$shell.CreateShortcut($link)
    if ($old.Description -notmatch '^Dandan PRO managed ([0-9]+[.][0-9]+[.][0-9]+)$') { exit 3 }
    $v=[version]$Matches[1]
    if ($v -gt [version]$env:DD_VERSION -and (Test-Path -LiteralPath $old.TargetPath)) { exit 4 }
    if ($old.TargetPath -eq $exe -and !$old.Arguments -and $v -eq [version]$env:DD_VERSION) { exit 0 }
}
$tmp=Join-Path $dir ([guid]::NewGuid().ToString()+'.lnk')
try {
    $s=$shell.CreateShortcut($tmp)
    $s.TargetPath=$exe
    $s.WorkingDirectory=$env:DD_ROOT
    $s.Description='Dandan PRO managed '+$env:DD_VERSION
    $s.IconLocation=$exe+',0'
    $s.Save()
    $saved=$shell.CreateShortcut($tmp)
    if (!(Test-Target $saved.TargetPath)) { [Console]::Error.WriteLine('Target: '+$saved.TargetPath+' expected '+$exe); exit 5 }
    if ($exists) { [IO.File]::Replace($tmp,$link,($tmp+'.bak')); [IO.File]::Delete($tmp+'.bak') }
    else { [IO.File]::Move($tmp,$link) }
    $saved=$shell.CreateShortcut($link)
    if (!(Test-Target $saved.TargetPath)) { exit 6 }
} finally {
    if (Test-Path -LiteralPath $tmp) { Remove-Item -LiteralPath $tmp -Force }
}
"""
    exe=Path(os.environ['SystemRoot'])/'System32/WindowsPowerShell/v1.0/powershell.exe'
    result=subprocess.run([str(exe),'-NoProfile','-NonInteractive','-Command',script],env=env,
        creationflags=subprocess.CREATE_NO_WINDOW,timeout=12,stdout=subprocess.DEVNULL,stderr=None if desktop is not None else subprocess.DEVNULL)
    if result.returncode==3:raise RuntimeError('같은 이름의 다른 바로가기가 있습니다. 이름을 바꾼 후 다시 시도하세요.')
    if result.returncode==4:return '더 최신 버전의 바탕화면 바로가기를 유지했습니다.'
    ensure(result.returncode==0,'바탕화면 쓰기 권한 및 Windows 바로가기 설정을 확인하세요. 코드 %s'%result.returncode)
    return '바탕화면 단단 PRO 바로가기 연결 완료 · v'+tag.lstrip('v')

def shortcut_status(folder,tag):
    try:return desktop_link(folder,tag)
    except RuntimeError as e:return '바로가기 실패 · '+str(e)
    except Exception:return '바로가기 실패 · 설정에서 다시 시도하세요.'
