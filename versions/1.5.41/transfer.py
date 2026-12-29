"""Single active worker over a private TLS connection. No timeout acquires ownership."""
import gzip, http.client, ipaddress, json, os, queue, secrets, ssl, subprocess, threading, time
from pathlib import Path
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

PORT=49618
LIMIT=16*1024*1024

def address(value):
    ip=ipaddress.IPv4Address(value.strip())
    if not any(ip in ipaddress.ip_network(block) for block in ('192.168.0.0/16','172.16.0.0/12','10.0.0.0/8')):
        raise ValueError('private address required')
    return str(ip)

def encode(obj):
    buf=json.dumps(obj,allow_nan=False,ensure_ascii=False).encode()
    if len(buf)>LIMIT:raise ValueError('history too large')
    return gzip.compress(buf,compresslevel=1)

def decode(buf):
    import io
    with gzip.GzipFile(fileobj=io.BytesIO(buf)) as z:
        data=z.read(LIMIT+1)
    if len(data)>LIMIT:raise ValueError()
    return json.loads(data)

def verify(w,data):
    from core import Broker,check,valid,active,key,positions,check_account,D,isolated
    account=w.api('/accounts')
    balance=float(check_account(account))
    check(w.path.stem==w.mode+'-'+str(int(account['user'])),'인계 계좌 불일치')
    original=w.bots
    try:
        w.bots=data['bots']
        for b in w.bots.values():
            if not active(b):continue
            valid(b['c'])
            check(not any(b.get(k) for k in ('closePending','retryUntil','errors','closing')),'미확정 상태 확인 필요')
            l=b.get('leg')
            check(bool(l)==bool(b.get('pos')) and b.get('watch'),'보유 상태 확인 필요')
            br=Broker(w,b)
            ps=positions(w.api,key(b))
            orders=br.pending()
            br.audit(ps,orders)
            if l:
                name='long' if b['side']==1 else 'short'
                check(not l.get('stopCheck') and not l.get('adding') and br.has_stop(name,orders) and isolated(ps[name],br.leverage)
                      and D(ps[name]['entry_price'])==D(l['entry']),'보호 주문·배율·평단 확인 필요')
    finally:
        w.bots=original
    return balance

def install(w,data):
    import core
    balance=verify(w,data)
    core.persist(w.path,data)
    w.data=data
    w.bots=data['bots']
    w.total=balance
    w.cache.clear()
    w.feeCache=core.livefees.Cache()
    w.nextHistory=0

class Endpoint(BaseHTTPRequestHandler):
    def log_message(self,*args):pass
    def do_POST(self):
        bridge=self.server.bridge
        if self.path!='/transfer' or not secrets.compare_digest(self.headers.get('Authorization','').encode(),bridge.token.encode()):
            self.send_error(403);return
        try:
            size=int(self.headers['Content-Length'])
            if not 0<size<=LIMIT:raise ValueError()
            request=decode(self.rfile.read(size))
            message=bridge.handle(request)
            payload=encode(message)
        except Exception:
            self.send_error(409);return
        self.send_response(200)
        self.send_header('Content-Length',str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

class SecureServer(ThreadingHTTPServer):
    def verify_request(self,request,client_address):
        try:
            address(client_address[0])
            return True
        except ValueError:
            return False

    def finish_request(self,request,client_address):
        request.settimeout(8)
        with self.context.wrap_socket(request,server_side=True) as conn:
            super().finish_request(conn,client_address)

class Galaxy:
    def __init__(self,w):
        self.w=w
        self.remote=w.data.get('desktopOwner')
        self.last=0
        self.mirror=None
        self.pending=None
        self.owner_file=w.path.with_suffix('.owner')
        self.lock=threading.RLock()
    def serve(self):
        root=self.w.path.parent
        cert=root/'peer.crt'
        private=root/'peer.key'
        secret=self.w.path.with_suffix('.peer')
        if not cert.exists() or not private.exists():
            subprocess.run(['openssl','req','-x509','-newkey','rsa:2048','-nodes','-days','3650','-subj','/CN=dandan.local',
                '-addext','subjectAltName=DNS:dandan.local','-keyout',str(private),'-out',str(cert)],check=True,stderr=subprocess.DEVNULL)
        if not secret.exists():
            secret.write_text(secrets.token_urlsafe(32))
        self.token=secret.read_text().strip()
        if len(self.token)<40:raise ValueError()
        cfg=dict(cert=cert.read_text(),token=self.token,account=self.w.path.stem)
        if input('최초 PC 연결 파일 생성은 PAIR · 기존 연결은 Enter > ')=='PAIR':
            dest=Path.home()/'storage/downloads/DandanPair.json'
            dest.write_text(json.dumps(cfg))
            print('DandanPair.json을 본인 PC로만 옮긴 뒤 다운로드 폴더에서 삭제하세요.')
        server=SecureServer(('0.0.0.0',PORT),Endpoint)
        server.bridge=self
        server.context=ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        server.context.load_cert_chain(cert,private)
        self.server=server
        threading.Thread(target=server.serve_forever,daemon=True).start()
    def handle(self,req):
        if req['account']!=self.w.path.stem or self.w.fatal:raise ValueError()
        if req['op']=='check':
            if not self.remote or self.remote!=req['session']:raise ValueError()
            return dict(done=True)
        if req['op']=='sync':
            with self.lock:
                if not self.remote or req['session']!=self.remote:raise ValueError()
                self.last=time.monotonic()
                self.mirror=req['data']
                action=self.pending if self.pending and time.monotonic()<self.until else None
                self.pending=None
                return dict(action=action)
        if req['op'] not in ('claim','release'):raise ValueError()
        result=queue.Queue()
        self.w.send('ownership',req,result,time.monotonic()+12)
        return result.get(timeout=80)
    def transition(self,req):
        import core
        w=self.w
        session=req['session']
        if not session or w.fatal:raise ValueError()
        if self.owner_file.exists() and self.owner_file.read_text()!=session:raise ValueError()
        with self.lock:
            if req['op']=='claim':
                if self.remote:
                    if self.remote!=session:raise ValueError()
                    if req.get('owned'):return dict(recovered=True)
                    return dict(data=w.data)
                verify(w,w.data)
                if not self.owner_file.exists():
                    self.owner_file.write_text(session)
                data=dict(w.data,desktopOwner=session)
                encode(dict(data=data))
                core.persist(w.path,data)
                self.remote=session
                self.last=0
                w.data=data
                self.mirror=data
                return dict(data=data)
            if not self.remote or session!=self.remote:raise ValueError()
            if req['op']=='check':return dict(done=True)
            data=req['data']
            if 'desktopOwner' in data:raise ValueError()
            install(w,data)
            self.remote=None
            self.mirror=None
            self.pending=None
            w.snapshot()
            return dict(done=True)

class Desktop:
    def __init__(self,w,cfg):
        self.w=w
        self.cfg=cfg
        self.session=cfg.get('session')
        self.last=0
        self.running=False
        self.ready=False
        self.since=0
    def call(self,op,**kw):
        ctx=ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        ctx.load_verify_locations(cadata=self.cfg['cert'])
        conn=http.client.HTTPSConnection(address(self.cfg['host']),PORT,timeout=3,context=ctx)
        import socket
        raw=socket.create_connection((address(self.cfg['host']),PORT),timeout=3)
        try:
            conn.sock=ctx.wrap_socket(raw,server_hostname='dandan.local')
            conn.sock.settimeout(6 if op=='sync' else 85)
            if ssl.DER_cert_to_PEM_cert(conn.sock.getpeercert(binary_form=True)).strip()!=self.cfg['cert'].strip():
                raise ValueError('certificate mismatch')
            conn.request('POST','/transfer',encode(dict(account=self.w.path.stem,op=op,session=self.session,**kw)),
                         {'Authorization':self.cfg['token']})
            r=conn.getresponse()
            if r.status!=200:raise ValueError()
            result=decode(r.read(LIMIT+1))
            if result.get('error'):raise RuntimeError('상대 기기 보유분·주문 대조 실패')
            return result
        finally:
            conn.close()
            raw.close()
    def save(self):
        import core
        core.save(self.w.path.with_suffix('.paired'),core.protect(json.dumps(self.cfg).encode()))
    def claim(self):
        w=self.w
        result=self.call('claim',owned=self.cfg.get('owned',False))
        if result.get('recovered'):
            if not self.cfg.get('owned'):raise RuntimeError('인계 미확정 · 갤럭시 재확인 필요')
            for b in w.bots.values():
                if b.get('leg'):b['watch']=True
            verify(w,w.data)
        else:
            data=result['data']
            if data.pop('desktopOwner')!=self.session:raise ValueError()
            try:install(w,data)
            except Exception:
                self.call('release',data=data)
                raise
        self.cfg['owned']=True
        self.save()
        self.ready=True
        self.last=time.monotonic()
        w.note(None,'PC 주문 담당 · 갤럭시 대기')
    def sync(self):
        if self.running or time.monotonic()-self.since<3:return
        import copy
        self.running=True
        self.since=time.monotonic()
        data=copy.deepcopy(self.w.data)
        def run():
            try:
                reply=self.call('sync',data=data)
                self.last=time.monotonic()
                action=reply.get('action')
                if action:self.w.send('peer_action',action,self.last)
            except Exception:pass
            finally:self.running=False
        threading.Thread(target=run,daemon=True).start()
    def release(self):
        verify(self.w,self.w.data)
        self.call("check")
        self.ready=False
        result=self.call('release',data=self.w.data)
        if not result.get('done'):raise ValueError()
        self.cfg['owned']=False
        self.save()
