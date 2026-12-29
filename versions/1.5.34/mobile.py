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
        if b.get('closePending'):p=None
        if b['archive'] and not tr:continue
        bnet=sum(x['net'] for x in tr);bw=sum(x['net']>0 for x in tr)
        td=sum(x['net'] for x in tr if date(x['end'])==today)
        yday+=sum(x['net'] for x in tr if date(x['end'])==prior)
        net+=bnet;gain+=td;base+=c['cap'];wins+=bw;count+=len(tr)
        for x in tr[-12:]:
            log.append(dict(name=c['name'][:32],coin=c['coin'],side=x['d'],end=x['end'],net=round(x['net'],6),fee=round(x['fees'],6),why=next((a for a in ('익절','손절','시간 종료','추적 손절','RSI 종료','중앙선','예약 종료','긴급') if x['exit'].startswith(a)),'기타 종료')))
        if b['archive']:continue
        amt=p.get('remain',p['qty']) if p else 0
        risk='종료 대조 대기' if b.get('closePending') else '주문 확인' if b.get('leg') and not p else '보유분 관리 꺼짐' if p and not b.get('watch') else '계좌 조회 오류' if '403' in b.get('note','') else '통신·주문 확인' if b.get('errors') or '신규 진입 정지' in b.get('note','') else ''
        rows.append(dict(id=i,canResume=bool(b.get('started') and not b.get('run') and not p and not b.get('leg')),name=c['name'][:32],coin=c['coin'],tf=c['tf'],lev=c['lev'],cap=c['cap'],run=bool(b['run']),pos=p['d'] if p else 0,entry=p['entry'] if p else None,mark=p['mark'] if p else None,quantity=amt,pnl=round(p['d']*amt*(p['mark']-p['entry']),6) if p else 0,net=round(bnet,6),today=round(td,6),count=len(tr),wins=bw,rsi=b.get('rsi'),seen=b.get('seen'),issue=risk))
    return dict(mode=mode,total=total,day=today,today=round(gain,6),yday=round(yday,6),base=base,net=round(net,6),wins=wins,count=count,bots=rows,history=sorted(log,key=lambda r:r['end'],reverse=True)[:12])
def project(s):
    if not re.fullmatch(r'[a-z][a-z0-9-]{4,28}[a-z0-9]',s):raise ValueError('Firebase 프로젝트 ID를 확인하세요.')
    return s
class NoRedirect(request.HTTPRedirectHandler):
    def redirect_request(self,*args):return None
# Firestore Spark. Anonymous device auth is bound by the owner's short-lived invitation.
import subprocess
def exchange(url,body=None,bearer='',method='POST'):
    h={'Content-Type':'application/json'}
    if bearer:h['Authorization']='Bearer '+bearer
    if url.startswith('https://securetoken.googleapis.com/'):
        from urllib.parse import urlencode
        h['Content-Type']='application/x-www-form-urlencoded'
        raw=urlencode(body).encode()
    else:raw=json.dumps(body,allow_nan=False).encode() if body is not None else None
    req=request.Request(url,raw,h,method=method)
    with request.build_opener(NoRedirect).open(req,timeout=20) as f:return json.loads(f.read(800000))
def helper(task):
    r=subprocess.run([str(Path(__file__).with_name('notify.exe'))],input=json.dumps(task).encode(),stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,timeout=10,check=True,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
    return json.loads(r.stdout)
def write_doc(rec,fields):
    from urllib.parse import urlencode
    url='https://firestore.googleapis.com/v1/projects/'+project(rec['site'])+'/databases/(default)/documents/relay/main?'
    query=urlencode([('currentDocument.exists','true')]+[('updateMask.fieldPaths',k) for k in fields])
    doc=exchange(url+query,{'fields':{k:{'stringValue':v} for k,v in fields.items()}},rec['token'],'PATCH')
    return {k:v['stringValue'] for k,v in doc['fields'].items() if 'stringValue' in v}
def new_device(site,code,report=lambda s:None):
    from urllib.parse import quote
    if project(site)!='dandan-pro':raise ValueError('project')
    report('1/4 · Firebase 설정 확인 중')
    cfg=exchange('https://'+site+'.web.app/__/firebase/init.json',method='GET')
    if cfg['projectId']!=site:raise ValueError()
    api=quote(cfg['apiKey'],safe='')
    report('2/4 · 기기 인증 중')
    auth=exchange('https://identitytoolkit.googleapis.com/v1/accounts:signUp?key='+api,{'returnSecureToken':True})
    report('3/4 · 알림 키 준비 중')
    rec=dict(site=site,api=api,uid=auth['localId'],token=auth['idToken'],refresh=auth['refreshToken'],until=time.time()+3000,**helper({'generate':True}))
    report('4/4 · 연결 코드 확인 중')
    write_doc(rec,dict(pc=rec['uid'],proof=code,code='',pub=rec['public']))
    return rec
def renew(rec):
    data=exchange('https://securetoken.googleapis.com/v1/token?key='+rec['api'],{'grant_type':'refresh_token','refresh_token':rec['refresh']})
    if data['user_id']!=rec['uid']:raise ValueError()
    rec.update(token=data['id_token'],refresh=data['refresh_token'],until=time.time()+3000)
def unpack_command(doc,t,session):
    c=json.loads(doc.get('cmd') or 'null')
    return c if valid_cmd(c,session,t) else None
def valid_cmd(c,session,t):
    return bool(isinstance(c,dict) and c.get('session')==session and c.get('action') in ('start','resume','stop','stopAll') and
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
    def capture(self,bots,total,mode,extra=(),synced=None,syncError=None):
        if not self.rec:return
        t=int(time.time());data=summary(bots,total,mode,t)
        data.update(resume=bool((self.rec or {}).get('resume')),closedAt=synced,closedError=bool(syncError),
                    botCount=data['count'],botWins=data['wins'],otherCount=len(extra),otherWins=sum(x['net']>0 for x in extra))
        data['count']+=len(extra);data['wins']+=data['otherWins']
        data['history']=sorted(data['history']+[dict(name='수동·기타',coin=x['coin'],side=x['d'],end=x['end'],net=x['net'],fee=x['fees'],why='계좌 종료') for x in extra[-12:]],key=lambda x:x['end'],reverse=True)[:12]
        with self.lock:
            self.data=data
            cur={b['id']:b for b in data['bots']}
            for i,b in cur.items():
                old=(self.prev or {}).get(i)
                if not old:continue
                reasons=[]
                if b['count']>old['count']:reasons.append(next((x['why'] for x in data['history'] if x['name']==b['name'] and x['coin']==b['coin']),'종료'))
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
        def persist(rec):save(self.path,protect(json.dumps(rec).encode()))
        if self.path.exists():
            try:
                rec=json.loads(protect(self.path.read_bytes(),True))
                if not rec.get('refresh'):raise ValueError()
                self.rec=rec;self.info('연결 확인 중')
            except Exception:self.info('새 연결 코드를 발급하세요.')
        ack=None;last_test='';last_day=None;last_sync=0;pending=[];attempts=0
        while not self.done.is_set():
            self.wake.clear()
            try:
                while not self.q.empty():
                    op,a=self.q.get_nowait();self.pending_start=None
                    if op=='permission':
                        enabled,uid=a
                        if not self.rec or self.rec['uid']!=uid:continue
                        rec=dict(self.rec,resume=enabled)
                        if not enabled:self.rec=rec
                        try:persist(rec)
                        except Exception:
                            if not enabled:self.path.unlink(missing_ok=True)
                            self.info('권한 저장 실패 · 연결을 다시 확인하세요');continue
                        with self.lock:
                            self.rec=rec;self.data=None;self.session=uuid.uuid4().hex
                        self.w.posted.emit(('permission',enabled));continue
                    if op=='unlink':
                        self.rec=None;self.path.unlink(missing_ok=True);self.data=None;self.prev=None;self.events=[];ack=None
                        self.info('PC 연결 해제 · 모바일에서도 서버 연결 삭제 필요');continue
                    try:
                        rec=new_device(*a,report=self.info)
                        persist(rec)
                    except error.HTTPError as e:
                        reason=('기기 인증 실패' if 'identitytoolkit.googleapis.com' in e.url else
                            '휴대폰에서 새 코드 발급 후 5분 내 입력하세요' if e.code in (403,404,400) else '네트워크 및 Firebase 상태 확인')
                        self.info(f'연결 실패 {e.code} · {reason}');continue
                    except (FileNotFoundError,subprocess.SubprocessError,PermissionError):
                        self.info('연결 실패 · notify.exe 실행 및 저장 폴더 권한 확인');continue
                    except (error.URLError,TimeoutError):
                        self.info('연결 지연 · PC 인터넷 확인 후 다시 시도하세요');continue
                    with self.lock:
                        self.rec=rec;self.prev=None;self.data=None;self.events=[]
                    self.session=uuid.uuid4().hex;ack=None;self.acks=queue.Queue();pending=[];last_day=None;last_test='';last_sync=0
                    self.info('기기 등록 완료 · 첫 상태 전송 대기')
                rec=self.rec
                if rec and self.data is not None:
                    if time.monotonic()-self.last>45:raise ValueError('stale')
                    if time.time()>rec['until']:renew(rec);persist(rec)
                    if not ack and not self.acks.empty():ack=self.acks.get_nowait()
                    with self.lock:data=self.data;events=list(self.events)
                    now=int(time.time())
                    fields=dict(state=json.dumps(data,ensure_ascii=False,allow_nan=False),session=self.session,stamp=str(now))
                    if ack:fields['ack']=json.dumps(dict(ack,time=now),ensure_ascii=False)
                    last_sync=time.monotonic()
                    doc=write_doc(rec,fields)
                    if doc['pc']!=rec['uid']:raise ValueError()
                    ack=None
                    with self.lock:self.events=[v for v in self.events if v not in events]
                    c=unpack_command(doc,int(time.time()),self.session)
                    self.pending_start=c['id'] if c and c['action'] in ('start','resume') else None
                    if c and c['id'] not in self.seen and self.q.empty() and not self.done.is_set():
                        self.seen.add(c['id'])
                        if c['action']=='start':self.w.posted.emit(('request',c))
                        else:self.w.send('remote',c)
                    self.info('최근 동기화 '+datetime.now(KST).strftime('%H:%M:%S')+' · Spark')
                    pending.extend(e['coin']+' '+e['kind'] for e in events if now-e['time']<300)
                    if last_day and last_day!=data['day']:pending.append('어제의 손익을 확인하세요')
                    last_day=data['day']
                    if doc.get('test') and last_test!=doc['test']:
                        last_test=doc['test']
                        if abs(now-int(last_test))<120:pending.append('알림 연결 테스트')
                    if not doc.get('sub'):pending=[]
                    if pending:
                        attempts+=1
                        try:
                            status=helper(dict(private=rec['private'],public=rec['public'],sub=json.loads(doc['sub']),title='단단 PRO · '+dict(live='실거래',paper='모의',testnet='테스트넷')[data['mode']],body=' · '.join(pending)[:150]))
                            if not 200<=status<300:raise ValueError()
                            pending=[];attempts=0
                        except Exception:
                            self.info('동기화 정상 · 알림 전송 실패, 휴대폰 알림 다시 등록')
                            if attempts>=3:pending=[];attempts=0
            except error.HTTPError as e:
                self.pending_start=None
                self.info('Firebase '+str(e.code)+' · 연결 코드 만료·기기 재등록·권한 확인')
            except Exception:self.pending_start=None;self.info('연결 실패 · PC 상태 및 네트워크 확인')
            self.wake.wait(15)
            if self.q.empty() and not self.done.is_set():self.done.wait(max(0,min(10,10-time.monotonic()+last_sync)))
