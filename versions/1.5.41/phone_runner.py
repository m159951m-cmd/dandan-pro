"""Local Galaxy control panel. No remote listener or API key persistence."""
import os, sys, time, json, threading, secrets, getpass, shutil, subprocess
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
import core, equity, closed, transfer, galaxy_home

HTML="""<!doctype html><html lang=ko><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1">
<title>단단 PRO</title><style>
body{background:#0b111c;color:#eef5ff;font:16px system-ui;max-width:560px;margin:auto;padding:20px}
section{padding:17px;background:#152133;border-radius:16px;margin:14px 0}h2{font-size:18px;margin:0 0 12px}small,p{color:#b2c4db;line-height:1.6}strong{font-size:25px;display:block;margin:8px 0;color:#63e3c1}button{border:0;background:#67e3c3;color:#08221b;border-radius:11px;font-weight:bold;padding:14px;margin:4px 5px 0 0;font-size:15px}button.stop{background:#552735;color:#ffb6bc}#notice{color:#ffd198}button:disabled{opacity:.4}</style>
<h2>단단 PRO　·　갤럭시 1.5.41</h2><small>진입·익절 지정가 고정 · 손절만 시장가</small><div id="notice"></div><div id="wallet"></div><div id="bots"></div>
<p>연속 시작은 운영 만료와 하루 횟수 제한 없이 다음 신호를 감시합니다. 일일 손실 한도와 재진입 대기는 유지합니다. 중지하면 신규 진입을 멈추고 기존 포지션을 관리합니다. Termux를 종료하면 감시가 멈춥니다.</p>
<script>
const token=location.hash.slice(1)||sessionStorage.auth;
history.replaceState(null,'','/');sessionStorage.auth=token;
const el=id=>document.getElementById(id);
function put(root,tag,value){const n=document.createElement(tag);n.textContent=value;root.append(n);return n}
async function request(body){
 const r=await fetch('/api',{method:'POST',headers:{'X-Auth':token},body:JSON.stringify(body),signal:AbortSignal.timeout(6000)});
 if(!r.ok)throw Error();return r.json()
}
let busy=false;
async function update(body={}){
 if(busy)return;busy=true;
 try{
 const state=await request(body);el('notice').textContent=state.notice;
 const w=el('wallet');w.replaceChildren();
 put(w,'small',state.mode+' · 선물 시드 USDT · '+state.at);
 put(w,'strong',state.value);put(w,'div','오늘 실현 '+state.today+' USDT');
 const list=el('bots');list.replaceChildren();
 for(const b of state.bots){
 const card=put(list,'section','');put(card,'h2',b.label);put(card,'small',b.status);put(card,'p',b.note);if(b.lastExit)put(card,'p',b.lastExit);
 for(const [action,label] of b.actions){
 const btn=put(card,'button',label);btn.className=action;
 btn.onclick=()=>{if(action=='start'&&!confirm(state.mode+' · '+b.label+' 신규 주문을 허용할까요?'))return;update({id:b.id,action})}
 }}
 }catch{el('notice').textContent='연결 끊김 · Termux와 Gate 주문 확인';el('bots').replaceChildren();el('wallet').replaceChildren()}
 finally{busy=false}
}
update();setInterval(()=>update(),3500)
</script></html>"""

class Panel:
    def __init__(self,worker):
        self.worker=worker
        self.auth=secrets.token_urlsafe(32)
        self.notice=''
        self.changed=0
        self.view=None
        self.pending=False
    def event(self,event):
        if event[0]=='view':
            self.view=event[1]
            self.changed=time.monotonic()
        elif event[0]=='error':
            self.notice=event[1]
        elif event[0]=='handled':
            self.pending=False
    def summary(self):
        bridge=self.worker.galaxy
        standby=bridge and bridge.remote
        data=bridge.mirror if standby and bridge.mirror else self.view
        stats=equity.stats(data,closed.extras(data),core.now())
        stale=time.monotonic()-self.changed>100
        rows=[]
        for i,b in data['bots'].items():
            if b['archive']:continue
            c=b['c']
            pos=b.get('pos')
            actions=[]
            if b['run']:
                actions=[['stop','중지']]
            elif core.active(b):
                if not b.get('watch'):actions=[['manage','보유분 관리 재개']]
            elif (standby or not stale) and not self.worker.fatal:
                actions=[['start','연속 시작']]
            status='감시 중' if b['run'] else '정지'
            if b.get('run') and b.get('continuous'):
                status='연속 감시 중'
                if b.get('retryUntil'):status='종료·계좌 확인 중'
                elif data.get('guard',{}).get('block'):status='일일 손실 한도 · 신규 진입 차단'
                elif not pos and b.get('cool',0)>core.now():status='자동 재진입 대기 · '+core.stamp(b['cool'],'%H:%M:%S')
            if pos:
                status+=' · '+('롱' if pos['d']==1 else '숏')+f" {pos.get('remain',pos['qty']):.8g}"
                status+=' · '+('관리 중' if b.get('watch') else '관리 꺼짐')
            leg=b.get('leg') or {}
            if leg.get('stopCheck'):status+=' · 보호 주문·체결 확인 필요'
            if leg.get('take'):status+=' · 익절 지정가 체결 대기'
            if leg.get('sl'):status+=' · Gate 손절 '+str(leg['sl'])
            if leg.get('localSL'):status+=' · 봇 손절 '+str(leg['localSL'])+' (실행 중만)'
            if leg.get('pendingSL'):status+=' · 보호 주문 확인 필요'
            label=f"{c['coin']} {c['tf']} · {c['name']} · {c['cap']:g} USDT × {c['lev']}"
            last=''
            if b.get('hist'):
                r=b['hist'][-1]
                last='최근 종료 '+core.stamp(r['end'],'%m/%d %H:%M')+' · '+str(r.get('exit','미확인'))+' · '+str(r.get('exitType','주문 방식 미확인'))
                if r.get('stopError'):last+=' · '+r['stopError']
            rows.append(dict(id=i,label=label,status=status,note=b['note'],actions=actions,lastExit=last))
        notice='저장 실패 · Gate 확인' if self.worker.fatal else '상태 갱신 지연 · Gate 확인' if stale else self.notice
        if self.pending:notice='요청 처리 중'
        if standby:
            notice='PC 주문 담당 · 갤럭시 대기'
            if time.monotonic()-bridge.last>20:
                notice='PC 연결 지연 · 주문 권한 확인 필요'
                for row in rows:row['actions']=[]
        elif bridge:notice='갤럭시 주문 담당 · '+notice
        if data.get('closedError'):notice+=' · 종료 내역 일부 미확인'
        if stats.get('change') is not None:
            notice+=f" · 시드 변화 {stats['change']:+.2f} USDT"
        return dict(mode='실거래' if self.worker.mode=='live' else '테스트넷',notice=notice,
                    at=core.stamp(stats['at'],'%m/%d %H:%M:%S') if 'at' in stats else '조회 대기',
                    today=f"{stats['today']:+,.4f}",value=f"{stats['value']:,.4f}" if 'value' in stats else '—',bots=rows)
    def command(self,body):
        if not body:return
        if self.pending:raise ValueError()
        for row in self.summary()['bots']:
            if row['id']==body.get('id') and any(a==body.get('action') for a,_ in row['actions']):
                bridge=self.worker.galaxy
                if bridge and bridge.remote:
                    with bridge.lock:
                        if not bridge.remote or bridge.pending:raise ValueError()
                        bridge.pending=body
                        bridge.until=time.monotonic()+10
                    return
                self.pending=True
                self.notice=''
                self.worker.send(body['action'],[row['id']])
                return
        raise ValueError()

class Handler(BaseHTTPRequestHandler):
    timeout=4
    def log_message(self,*args):pass
    def reply(self,status,content='',mime='text/plain'):
        raw=content.encode()
        self.send_response(status)
        self.send_header('Content-Type',mime+'; charset=utf-8')
        self.send_header('Cache-Control','no-store')
        self.send_header('Content-Security-Policy',"default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; connect-src 'self'; frame-ancestors 'none'")
        self.send_header('Content-Length',str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)
    def do_GET(self):
        if self.headers.get('Host')!=self.server.host or self.path!='/':return self.reply(403)
        self.reply(200,HTML,'text/html')
    def do_POST(self):
        panel=self.server.panel
        if (self.path!='/api' or self.headers.get('Host')!=self.server.host or
            self.headers.get('Origin')!='http://'+self.server.host or
            not secrets.compare_digest(self.headers.get('X-Auth','').encode(),panel.auth.encode())):
            return self.reply(403)
        try:
            n=int(self.headers['Content-Length'])
            if not 1<=n<=256:raise ValueError()
            body=json.loads(self.rfile.read(n))
            if not isinstance(body,dict):raise ValueError()
            panel.command(body)
        except (ValueError,TypeError):return self.reply(400)
        self.reply(200,json.dumps(panel.summary()),'application/json')

def main():
    import fcntl, phone_update
    os.umask(0o077)
    core.HOME=Path.home()/'.dandan'
    core.HOME.mkdir(exist_ok=True)
    args=sys.argv[1:]
    exe=Path(sys.argv[0]).resolve()
    if args==['--self-test']:
        print(phone_update.VERSION);return
    if len(args)==2 and args[0]=='--stage':
        path=Path(args[1])
        if path.parent.parent!=core.HOME or path.name!='candidate.pyz' or path.parent.is_symlink():raise ValueError()
        return phone_update.stage(path)
    if args not in ([],['--updated'],['--install'],['--install-auto'],['--auto-off']):raise ValueError()
    lock=open(core.HOME/'runner.lock','a')
    try:fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    except BlockingIOError:
        if args and args!=['--updated']:
            print('기존 단단 실행 중 · 설치하지 않았습니다. 정상 종료 후 다시 시도하세요.');sys.exit(2)
        galaxy_home.reopen(core.HOME)
        return
    flag=core.HOME/'auto.enabled'
    if args in (['--install'],['--install-auto'],['--auto-off']):
        if args!=['--auto-off']:
            galaxy_home.install(exe,Path.home())
        if args==['--install-auto']:galaxy_home.private_write(flag,b'1',0o600)
        else:flag.unlink(missing_ok=True)
        print('갤럭시 '+phone_update.VERSION+' · 자동 업데이트 '+('켜짐' if flag.exists() else '꺼짐'))
        return
    if not args:phone_update.update(core.HOME,exe)
    print('단단 PRO 갤럭시 '+phone_update.VERSION+' · 자동 업데이트 '+('켜짐' if flag.exists() else '꺼짐'))
    mode=input('실거래는 LIVE 입력 · Enter는 테스트넷 > ')
    worker=core.Worker('live' if mode=='LIVE' else 'testnet')
    worker.phoneSession=True
    panel=Panel(worker)
    worker.posted.connect(panel.event)
    if not sys.stdin.isatty():raise ValueError('Termux 직접 실행 필요')
    worker.command('login',[getpass.getpass('Gate API Key > ').strip(),getpass.getpass('Gate Secret > ').strip()],False)
    if not worker.bots and not worker.data.get('desktopOwner'):
        backup=Path.home()/'storage/downloads/DandanBackup.json'
        data=json.loads(backup.read_text(encoding='utf8'))
        if data.get('source')!=worker.path.stem:raise ValueError('백업 계정 불일치')
        if not data['bots'] or any(core.active(b) for b in data['bots'].values()):raise ValueError('정지 상태 백업 필요')
        for b in data['bots'].values():core.valid(b['c'])
        account=worker.api('/accounts')
        if str(account['user'])!=worker.path.stem.split('-')[-1]:raise ValueError('계정 확인 필요')
        equity.record(data,account,core.now())
        worker.data=data
        worker.bots=data['bots']
        worker.store()
        worker.load(account['user'])
    paired=worker.path.with_suffix('.peer').exists() or worker.data.get('desktopOwner')
    if paired or input('PC 자동 인계 사용은 LINK · 단독 실행 Enter > ')=='LINK':
        worker.galaxy=transfer.Galaxy(worker)
        worker.galaxy.serve()
    elif input('PC 봇 종료 확인 후 OK 입력 > ')!='OK':return
    worker.relay.start=lambda path:None
    worker.snapshot()
    server=galaxy_home.PanelServer(('127.0.0.1',0),Handler)
    server.panel=panel
    server.host='127.0.0.1:'+str(server.server_port)
    server.enable_launcher(core.HOME)
    url='http://'+server.host+'/#'+panel.auth
    if shutil.which('termux-wake-lock'):subprocess.run(['termux-wake-lock'])
    thread=threading.Thread(target=worker.loop,daemon=True)
    thread.start()
    try:
        print('단단 PRO 실행 중 · 관리 화면을 다시 열려면 홈 아이콘을 누르세요.')
        galaxy_home.open_panel(url)
        while thread.is_alive():
            try:server.serve_forever()
            except KeyboardInterrupt:
                if worker.galaxy and worker.galaxy.remote:
                    print('PC가 주문을 담당 중입니다. PC 앱에서 먼저 인계하세요.')
                    continue
                if panel.pending or any(core.active(b) for b in worker.bots.values()):
                    print('먼저 봇 정지 및 Gate 보유분·주문 확인')
                    continue
                worker.send('quit')
                thread.join(10)
    finally:
        server.server_close()
        if shutil.which('termux-wake-unlock'):subprocess.run(['termux-wake-unlock'])
if __name__=='__main__':
    try:main()
    except FileNotFoundError:
        print('다운로드 폴더에 DandanBackup.json 파일과 저장소 권한을 확인하세요.')
        sys.exit(1)
    except Exception as e:
        print('실행 실패 ·',core.explain(e))
        sys.exit(1)
