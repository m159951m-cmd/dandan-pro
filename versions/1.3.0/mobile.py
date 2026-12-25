"""Optional owner-only relay. No Gate credentials, account IDs or raw logs on the wire."""
import json,os,re,threading,time,queue,uuid
from urllib import request,error
from pathlib import Path
from datetime import datetime,timezone,timedelta
KST=timezone(timedelta(hours=9))
def date(t):return datetime.fromtimestamp(t,KST).strftime('%Y-%m-%d')
def summary(bots,total,mode,t):
    today=date(t);prior=date(t-86400)
    rows=[];log=[];gain=net=base=yday=0.;wins=count=0
    for i,b in bots.items():
        c=b['c'];tr=b['hist'];p=b.get('pos')
        if b['archive'] and not tr:continue
        bnet=sum(x['net'] for x in tr);bw=sum(x['net']>0 for x in tr)
        td=sum(x['net'] for x in tr if date(x['end'])==today)
        yday+=sum(x['net'] for x in tr if date(x['end'])==prior)
        net+=bnet;gain+=td;base+=c['cap'];wins+=bw;count+=len(tr)
        for x in tr[-12:]:
            log.append(dict(name=c['name'][:32],coin=c['coin'],side=x['d'],end=x['end'],net=round(x['net'],6),fee=round(x['fees'],6),why=next((a for a in ('익절','손절','시간 종료','추적 손절','RSI 종료','중앙선','예약 종료','긴급') if x['exit'].startswith(a)),'기타 종료')))
        if b['archive']:continue
        amt=p.get('remain',p['qty']) if p else 0
        risk='주문 확인' if b.get('leg') and not p else '보유분 관리 꺼짐' if p and not b.get('watch') else '계좌 조회 오류' if '403' in b.get('note','') else '통신·주문 확인' if b.get('errors') or '신규 진입 정지' in b.get('note','') else ''
        rows.append(dict(id=i,name=c['name'][:32],coin=c['coin'],tf=c['tf'],lev=c['lev'],cap=c['cap'],run=bool(b['run']),pos=p['d'] if p else 0,entry=p['entry'] if p else None,mark=p['mark'] if p else None,quantity=amt,pnl=round(p['d']*amt*(p['mark']-p['entry']),6) if p else 0,net=round(bnet,6),today=round(td,6),count=len(tr),wins=bw,rsi=b.get('rsi'),seen=b.get('seen'),issue=risk))
    return dict(mode=mode,total=total,day=today,today=round(gain,6),yday=round(yday,6),base=base,net=round(net,6),wins=wins,count=count,bots=rows,history=sorted(log,key=lambda r:r['end'],reverse=True)[:12])
def project(s):
    if not re.fullmatch(r'[a-z][a-z0-9-]{4,28}[a-z0-9]',s):raise ValueError('Firebase 프로젝트 ID를 확인하세요.')
    return s
class NoRedirect(request.HTTPRedirectHandler):
    def redirect_request(self,*args):return None
def post(site,action,body,token=''):
    url='https://'+project(site)+'.web.app/api/'+action
    headers={'Content-Type':'application/json'}
    if token:headers['Authorization']='Bearer '+token
    req=request.Request(url,json.dumps(body,allow_nan=False).encode(),headers,method='POST')
    with request.build_opener(NoRedirect).open(req,timeout=9) as f:
        return json.loads(f.read(65536))
def valid_cmd(c,session,t):
    return bool(isinstance(c,dict) and c.get('session')==session and c.get('action') in ('start','stop','stopAll') and
        isinstance(c.get('expires'),int) and 0<c['expires']-t<=60 and
        re.fullmatch('[a-f0-9]{32}',c.get('id','')) and
        (c.get('bot')=='*' if c['action']=='stopAll' else re.fullmatch('[a-f0-9]{12}',c.get('bot',''))))
class Relay:
    def __init__(self,w):
        self.w=w;self.session=uuid.uuid4().hex;self.rec=None;self.path=None
        self.data=None;self.last=0;self.q=queue.Queue();self.acks=queue.Queue();self.lock=threading.Lock()
        self.pending_start=None;self.events=[];self.prev=None;self.seen=set();self.done=threading.Event();self.wake=threading.Event()
    def start(self,path):
        self.path=path.with_suffix('.phone.bin')
        threading.Thread(target=self.loop,daemon=True).start()
    def info(self,s):self.w.posted.emit(('mobile',s))
    def capture(self,bots,total,mode):
        if not self.rec:return
        t=int(time.time());data=summary(bots,total,mode,t)
        with self.lock:
            self.data=data
            cur={b['id']:b for b in data['bots']}
            for i,b in cur.items():
                old=(self.prev or {}).get(i)
                if not old:continue
                reasons=[]
                if b['count']>old['count']:reasons.append('종료')
                if b['pos'] and not old['pos']:reasons.append('진입')
                if b['issue'] and old['issue']!=b['issue']:reasons.append('오류')
                if old['run'] and not b['run']:reasons.append('정지')
                for msg in reasons:self.events.append(dict(id=uuid.uuid4().hex,kind=msg,coin=b['coin'],time=t))
                if reasons:self.wake.set()
            self.prev=cur;self.events=self.events[-24:]
    def configure(self,op,*args):self.q.put((op,args));self.wake.set()
    def ack(self,c,message):self.acks.put(dict(id=c['id'],message=message));self.wake.set()
    def loop(self):
        from core import protect,save
        if self.path.exists():
            try:self.rec=json.loads(protect(self.path.read_bytes(),True));self.info('연결 확인 중')
            except Exception:self.info('저장된 연결을 열지 못했습니다. 다시 연결하세요.')
        ack=None
        while not self.done.is_set():
            try:
                while not self.q.empty():
                    op,a=self.q.get_nowait();self.pending_start=None
                    if op=='unlink':
                        self.rec=None;self.path.unlink(missing_ok=True);self.data=None;self.prev=None;self.events=[];ack=None
                        self.info('PC 연결 해제 · 휴대폰에서도 기기 삭제 가능');continue
                    site,code=a
                    reply=post(site,'pair',{'code':code,'mode':self.w.mode})
                    if not re.fullmatch(r'[a-f0-9]{64}',reply['key']):raise ValueError()
                    rec=dict(site=site,key=reply['key'])
                    save(self.path,protect(json.dumps(rec).encode()));self.rec=rec;self.prev=None;self.data=None;self.events=[];ack=None
                    self.info('기기 등록 완료 · 첫 상태 전송 대기')
                if self.rec and self.data is not None:
                    if not ack and not self.acks.empty():ack=self.acks.get_nowait()
                    with self.lock:data=self.data;events=list(self.events)
                    if time.monotonic()-self.last>45:
                        self.info('PC 매매 루프 지연 · 동기화 중단')
                    else:
                        reply=post(self.rec['site'],'sync',dict(session=self.session,state=data,events=events,ack=ack),self.rec['key'])
                        ack=None
                        with self.lock:self.events=[v for v in self.events if v not in events]
                        self.info('최근 동기화 '+datetime.now(KST).strftime('%H:%M:%S')+' · '+self.rec['site'])
                        c=reply.get('command')
                        self.pending_start=c.get('id') if c and c.get('action')=='start' else None
                        if c and valid_cmd(c,self.session,int(time.time())) and c['id'] not in self.seen and self.q.empty():
                            self.seen.add(c['id'])
                            if c['action']=='start':self.w.posted.emit(('request',c))
                            else:self.w.send('remote',c)
            except error.HTTPError as e:self.pending_start=None;self.info('연결 오류 '+str(e.code)+' · 프로젝트와 연결 코드를 확인하세요.')
            except Exception:self.pending_start=None;self.info('동기화 실패 · 네트워크 및 기기 연결 확인')
            self.wake.wait(15);self.wake.clear()
