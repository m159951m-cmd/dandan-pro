import equity,transfer
import ctypes as ct,os,time,json,socket,threading,logging
from pathlib import Path
from bot import *
import mobile,closed,livefees
from PySide6.QtCore import QObject,Signal
HOME=Path(os.getenv('LOCALAPPDATA',str(Path.home())))/'DandanPRO'
def protect(data,decode=False):
    class Blob(ct.Structure):
        _fields_=[('size',ct.c_uint32),('ptr',ct.c_void_p)]
    raw=ct.create_string_buffer(data)
    inp=Blob(len(data),ct.addressof(raw))
    out=Blob()
    func=ct.windll.crypt32.CryptUnprotectData if decode else ct.windll.crypt32.CryptProtectData
    if not func(ct.byref(inp),None,None,None,None,1,ct.byref(out)):
        raise RuntimeError('Windows 계정 암호화 처리 실패')
    try: return ct.string_at(out.ptr,out.size)
    finally:
        ct.memset(out.ptr,0,out.size)
        ct.windll.kernel32.LocalFree(ct.c_void_p(out.ptr))

def save(path,data):
    temp=path.with_suffix('.tmp')
    temp.write_bytes(data)
    os.replace(temp,path)

def desc(exc):
    if isinstance(exc,RuntimeError):
        return str(exc)[:160]
    if isinstance(exc,OSError):return '연결 또는 파일 접근 실패 · 네트워크와 저장 경로를 확인하세요'
    return '응답 또는 저장 상태 확인 필요 ('+type(exc).__name__+')'

from rules import *
import queue,copy,re
def explain(e):
    msg=desc(e) if not isinstance(e,ValueError) else '입력값 또는 응답 형식 확인'
    if 'IP_FORBIDDEN' in msg:return '허용 IP 불일치 · 핫스팟 공인 IP 확인'
    if '403' in msg:return msg+' · 접근 거부 · IP 불일치로 확정할 수 없습니다. 계좌 진단에서 권한과 실패 단계를 확인하세요.'
    return msg
def keyfile(env):return HOME/(env+'.bin')
def fresh():return dict(bots={},log=[],daily=1.,guard={},lossMode='balance')
def loss_status(data):
    g=data['guard']
    if g.get('date')!=day(now()) or not any(active(b) for b in data['bots'].values()) or not g.get('limit'):
        return '일일 손실 · 감시 시작 후 계산'+(' · 기존 차단 유지' if g.get('date')==day(now()) and g.get('block') else '')
    reason=('한도 도달 · 신규 진입 차단' if g['loss']>=g['limit'] else '이전 차단 유지 · 적용으로 재검사') if g.get('block') else '한도 미만'
    mode='봇 실현손익' if data.get('lossMode')=='realized' else '잔고 변동'
    return (f"{mode} · 기준액 {g['cap']:,.4f} · 한도 {data['daily']:g}% ({g['limit']:,.4f} USDT)\n"
            f"오늘 손실 {g['loss']:,.4f} · 남은 한도 {max(0,g['limit']-g['loss']):,.4f} USDT · {reason}")
def persist(path,data):
    tmp=path.with_suffix('.tmp')
    with tmp.open('wb') as f:
        f.write(json.dumps(data,ensure_ascii=False,allow_nan=False).encode());f.flush();os.fsync(f.fileno())
    os.replace(tmp,path)
MAX_LEVERAGE=20
def valid(c):
    check(type(c.get('marketTP',False)) is bool,'익절 방식 설정 확인 필요')
    check(type(c.get('fullEntry',False)) is bool and not (c.get('fullEntry') and is_patrick(c)),'전량 진입 설정 확인 필요')
    check(type(c.get('lev')) is int and 1<=c['lev']<=MAX_LEVERAGE,f'격리 배율은 1~{MAX_LEVERAGE}배 정수로 설정하세요.')
    check(0<value(c,'sl')<.8/c['lev'],f"{c['lev']}배에서는 가격 기준 손절 폭을 {80/c['lev']:.5g}% 미만으로 설정하세요.")
    check(type(c.get('wait',3))==int and 1<=c.get('wait',3)<=10,'진입 대기는 1~10초입니다.')
    check(re.fullmatch('[A-Z0-9]{1,24}',c['coin']) and c['name'].strip(),'이름과 종목을 확인하세요')
    check(c['tf'] in intervals and 0<c['cap']<=1000000 and 0<value(c,'tp')<1,'배율·금액·손절·익절 범위를 확인하세요')
    check(c['fast']<c['mid']<c['slow'] and c['macf']<c['macs'],'단기 < 중기 < 장기 및 MACD 단기 < 장기로 입력하세요')
    check(type(c.get('kind',0))==int and 0<=c.get('kind',0)<len(names),'전략 확인')
    if is_crsi(c):
        check(0<c['crLow']<50<c['crHigh']<100 and c['direction'] in (0,1,2),'CRSI 기준값 확인')
        check(3<=c['hold']<=1380 and not any(c.get(k) for k in ('center','exitL','exitS','onStart','roi')),'CRSI 청산 설정 확인')
        check(50<c.get('crExitLong',70)<=100 and 0<=c.get('crExitShort',30)<50 and 0<=c.get('crFee',.075)<=1 and 0<=c.get('crSlip',.025)<=1,'CRSI 익절 기준 및 예상 비용 확인')
        return
    if is_rsi(c):
        check(2<=c['rsi']<=200 and not c['center'],'RSI 전용 전략은 RSI 조건만 사용합니다.')
        check(all(len(rule)==3 and rule[0] in RSI_METRICS and rule[1] in range(4) and math.isfinite(rule[2]) and 0<=rule[2]<=100 for k in ('L','S') for rule in c[k]),'RSI 전략 규칙 및 0~100 기준값 확인')
    if is_patrick(c):
        check(c['kind'] in (6,7,8) and c['hold']*60>=intervals[c['tf']],'전략 및 최대 보유시간 확인')
        check(c['tf'] in ('5m','15m') and 12<=c['boxBars']<=144 and 1<=c['zone']<=25 and c['pole']>0 and not (c['splitEntry'] or c['roi']),'박스 전략은 5분·15분봉, 구조적 손절만 지원합니다.')
        return
    for k in ('L','S'):
        if c['direction']!=('LS'.index(k)^1)+1:check(c[k],'사용하는 방향별로 한 개 이상의 조건이 필요합니다.')
    check(c['hold']*60>=intervals[c['tf']],'최대 보유시간은 시간봉 이상으로 입력하세요')
def configbook(data,c,old=None):
    valid(c);bots=data['bots'];v=1;group=uuid.uuid4().hex[:10]
    if old:
        b=bots[old];check(not b.get('run') and not b.get('pos') and not b.get('leg'),'보유 또는 운영 중에는 변경할 수 없습니다.')
        if b['c']==c:return old
        group=b['group'];v=b['v']+1;b['archive']=True
    i=uuid.uuid4().hex[:12]
    bots[i]=dict(c=c,v=v,group=group,hist=[],run=False,note='시작 대기',created=now(),archive=False)
    return i
def ranking_groups(bots):
    groups={}
    for i,b in bots.items():
        group=b.get('group') or i
        groups.setdefault(group,[]).append((i,b))
    return [sorted(v,key=lambda item:(item[1]['v'],item[0])) for v in groups.values()
            if any(not b['archive'] or b['hist'] for _,b in v)]

def key(b):return b['c']['coin']+'_USDT'
def title(b):return b['c']['name']+' · v'+str(b['v'])
def active(b):return b.get('run') or b.get('pos') or b.get('leg')
def conflict(b,bots,d):
    for a in bots:
        if key(a)!=key(b):continue
        if a.get('pos',{}).get('d')==d or a.get('leg') and a['side']==d:return True
    return False
def result(b):return sum(r['net'] for r in b['hist'])
def group_result(b,bots):
    group=b.get('group')
    return sum(result(x) for x in bots.values() if x.get('group')==group) if group else result(b)
class ClosePending(RuntimeError):pass
class HistoryDelay(ClosePending):pass
RECOVERY_SECONDS=120
def reconcile(api,b,manual=False):
    l=b['leg'];p=b['pos'];side='long' if p['d']==1 else 'short'
    rows=api('/position_close',contract=key(b),limit=50)
    def need(ok,reason):
        if not ok:raise ClosePending('Gate 종료 대조 대기 · '+reason+' · 보유 기록 확인 필요')
    same=[x for x in rows if x.get('contract')==key(b) and x.get('side')==side]
    if not same:raise HistoryDelay('Gate 종료 대조 대기 · 해당 종목·방향 내역 없음')
    timed=[x for x in same if abs(float(x.get('first_open_time') or 0)-l['opened'])<=15]
    if not timed and all(0<float(x.get('time') or 0)<l['opened']-15 for x in same):
        raise HistoryDelay('Gate 종료 대조 대기 · 이전 거래만 조회됨')
    need(timed,'최초 진입 시각 불일치')
    quantity=abs(D(l.get('wantedFilled',l['n'])))
    matched=[x for x in timed if quantity>0 and abs(D(x['max_size']))==quantity]
    need(matched,'최대 계약 수량 불일치')
    entry=D(l['entry'])
    hits=[x for x in matched if D(x[side+'_price'])==entry]
    if not hits and manual and len(matched)==1 and D(l.get('added','0'))>0:
        tick=D(l.get('tick','0'))
        price=D(matched[0][side+'_price'])
        if price>0 and 0<tick<entry and abs(price-entry)<=tick:
            hits=matched
    need(hits,'평단 불일치' if len(matched)==1 else '종료 후보 여러 건')
    need(len(hits)==1,'종료 후보 여러 건')
    x=hits[0];out=float(x['short_price' if side=='long' else 'long_price'])
    check(out>0 and float(x['time'])>=p['start']-15,'체결 단가·시간 확인 필요')
    maker=abs(float(l.get('closedTP',0)));volume=abs(float(l.get('wantedFilled',l['n'])))
    ratio=((0 if l.get("entryTif")=="fok" else volume-abs(float(l.get('added',0))))+maker)/(2*volume)*100 if l.get('strategy')=='maker12' else 0.
    return dict(**p,closekey=closed.fingerprint(x),maker=ratio,end=int(float(x['time'])),out=out,exit=b.get('cause','Gate 종료 · '+str(x.get('text',''))[:24]),fees=abs(float(x['pnl_fee'])),fund=float(x['pnl_fund']),net=float(x['pnl']))
from maker import Maker,book
class Broker(Maker,Bot):
    def __init__(self,w,b):
        self.w=w;self.b=b;self.api=w.api;self.contract=key(b);c=b['c'];self.leverage=c['lev']
        self.stop=D(str(value(c,'sl')));self.target=D(str(value(c,'tp')))
        self.s={'count':0,'long':{},'short':{}}
        if b.get('leg'):self.s['long' if b['side']==1 else 'short']=b['leg']
        self.log=lambda fmt,*args:w.note(b,fmt%args)
    def save(self,**kw):
        self.s.update(kw);l=self.s['long' if self.b['side']==1 else 'short']
        if l:self.b['leg']=l
        else:self.b.pop('leg',None)
        self.w.store()
    def audit(self,ps,orders):
        allowed=set()
        for a in self.w.bots.values():
            if key(a)!=self.contract or not a.get('leg'):continue
            leg=a['leg'];allowed.update(leg['ids'])
            check(leg['phase']=='active','미확정 주문이 있습니다. Gate 확인 필요')
        check(set(orders)==allowed,'기존 조건 주문 또는 보호 주문 변경')
        for k,p in ps.items():
            side=1 if k=='long' else -1
            match=[a for a in self.w.bots.values() if key(a)==self.contract and a.get('leg') and a['side']==side]
            check(len(match)<=1 and D(p['size'])==(D(match[0]['leg']['n']) if match else 0),'외부 포지션 또는 수량 불일치')
        allowed_tp={a['leg']['take'].get('id') for a in self.w.bots.values() if key(a)==self.contract and a.get('leg',{}).get('take') and a['leg']['take'].get('id')}
        allowed_tp.update(a['leg']['rest']['id'] for a in self.w.bots.values() if key(a)==self.contract and a.get('leg',{}).get('rest',{}).get('id'))
        actual=self.api('/orders',contract=self.contract,status='open',limit=100)
        check({str(x['id']) for x in actual}==allowed_tp and len(actual)<100,'미확인 일반 주문 또는 익절 주문 변경')
    def open(self,z,cut,amount,meta):
        w=self.w;b=self.b;c=b['c'];d=z[0];limits(meta,self.contract,c['lev'])
        ps=positions(self.api,self.contract);self.audit(ps,self.pending())
        if not all(isolated(p,self.leverage) for p in ps.values()):
            check(all(not D(p['size']) for p in ps.values()),'보유 중 레버리지 변경 금지')
            self.api('/dual_comp/positions/'+self.contract+'/leverage','POST',leverage=self.leverage)
        acc=self.api('/accounts');bal=check_account(acc)
        check(w.losscheck(float(bal)) and float(bal)>=w.allocated(),'일일 한도 또는 계좌 잔액 확인')
        m=self.api('/contracts/'+self.contract,public=True);tick=D(m['order_price_round']);px=D(m['last_price'])
        check(max(abs(float(px)/z[3]-1),abs(float(m['mark_price'])/z[3]-1))<=.002,'종가 이격 0.2% 초과')
        check(min(self.stop,self.target)*px>=2*tick,'호가 단위 대비 목표폭 부족')
        bid,ask=book(self.api,self.contract)
        limit=rounded(bid if d>0 else ask,tick,d<0)
        if c.get('fullEntry'):limit=rounded(ask if d>0 else bid,tick,d>0)
        check(abs(float(limit)/z[3]-1)<=.002,'최우선 호가 이격 초과')
        price=D(limit);mult=D(m['quanto_multiplier'])
        if is_patrick(c):
            lv=patrick.levels(c,z,float(limit))
            check(lv,'박스 목표 이탈 또는 손절 한도 초과')
            check(min(abs(D(limit)-D(str(x))) for x in lv)>=2*tick,'박스 호가 간격 부족')
        split=c.get('splitEntry')
        check(type(split) is bool,'분할 설정 누락 · 봇 수정에서 진입 방식 확인 후 저장하세요.')
        budget=D(str(amount))
        check(budget<=D(acc['available']),'사용 가능 증거금 부족')
        first=budget/2 if split else budget
        n=qty(m,first,D(acc['available']),price,price*self.stop,self.leverage)
        check(n>0,'최소 수량 미달 또는 잔액 부족')
        current=positions(self.api,self.contract);self.audit(current,self.pending())
        check(all(isolated(p,self.leverage) and D(p['size'])==D(ps[k]['size']) for k,p in current.items()) and 0<=now()-cut<=min(45,intervals[c['tf']]-1),'배율·보유량·신호 시각 재확인 필요')
        if is_crsi(c):
            step=intervals[c['tf']]
            checked=now()
            check(0<=checked-cut<=12 and checked//step==cut//step,'CRSI 신호 지연 · 주문 생략')
            recent=w.cache[(self.contract,c['tf'],cut//step*step)][1]
            current=list(crsi_series([v[4] for v in recent]+[float(px)]))[-1][1]
            check(crsi_signal(c,current,float(px))[0]==d,'CRSI 범위 이탈 · 주문 생략')
        check(not w.cancel.is_set() and (not b['expiry'] or now()<b['expiry']),'진입 중지됨')
        b.update(side=d,signal=z,unit=float(mult))
        check(not any(a.get('leg') and (a['leg'].get('phase')!='active' or a.get('errors')) for a in w.bots.values()),'미확정 주문 확인 필요')
        second=None
        if split:
            half=first
            at=D(rounded(price*(1-d*self.stop),tick,d>0))
            second=qty(m,half,D(acc['available']),at,at*self.stop,self.leverage)
            check(n>0 and second>0,'분할 진입 최소 수량 부족')
            check(n+second<=D(str(m['order_size_max'])),'분할 합산 최대 수량 초과')
            emergency=D(rounded((price*n+at*second)/(n+second)*(1-d*self.stop),tick,d>0))
            check((price-at)*d>0 and (at-emergency)*d>0 and emergency>0,'분할 손절 호가 간격 부족')
            self.log('2분할 목표 각 %.2f USDT · 1차 %.2f · 2차 %.2f',half*self.leverage,n*price*mult,second*at*mult)
        check(c.get('splitEntry') is split and (second is not None)==split,'분할 설정 변경 감지 · 주문 차단')
        check(n*price*mult<=first*self.leverage,'1차 목표 금액 초과 · 주문 차단')
        if split:check(second*at*mult<=first*self.leverage,'2차 목표 금액 초과 · 주문 차단')
        self.log('%s 1차 주문 계획 · 기준 %.2f USDT × %s배 · %s개 @ %s · %.2f USDT','2분할' if split else '단일',budget,self.leverage,n*mult,limit,n*price*mult)
        if w.peer_blocked():
            self.log('갤럭시 연결 지연 · 진입 보류');return
        self.enter(n*d,limit,second,tick)
        if b.get('leg'):
            self.rebuild()
            if is_crsi(c) and b.get('pos'):w.feeCache.quote(self.api,self.contract,b)
    def rebuild(self):
        b=self.b;l=b['leg']
        if 'entry' in l and not b.get('pos'):
            b['pos']=newpos(b['c'],b['signal'],l['opened'],float(l['entry']),abs(float(l['n']))*b['unit'])
            b['pos']['contracts']=abs(float(l['n']));b['pos']['order']=l.get('order','');self.save()
    def monitor(self):
        b=self.b;self.rebuild();l=b['leg'];name='long' if b['side']==1 else 'short'
        if l.get('strategy')=='maker12':return self.watch_maker(l,name)
        p=positions(self.api,self.contract)[name];orders=self.pending()
        if not D(p['size']):
            self.clear_flat(l,name,orders);return False
        check(b.get('pos') and D(p['size'])==D(l['n']) and D(p['entry_price'])==D(l['entry']),'외부 변경 또는 미확정 체결 · Gate 직접 확인')
        b['pos']['mark']=float(p['mark_price'])
        if not isolated(p,self.leverage) or not self.protected(name,orders) or l['phase']!='active':
            b['run']=False;raise RuntimeError('보호 주문 또는 배율 이상 · 자동 종료 보류 · Gate 즉시 확인')
        return True
    def clear_flat(self,l,name,orders):
        b=self.b
        for oid in set(l['ids']).intersection(orders):self.api('/price_orders/'+str(int(oid)),'DELETE')
        check(not set(l['ids']).intersection(self.pending()),'조건 주문 정리 대기')
        check(b.get('pos'),'주문 결과 미확정 · Gate 주문 내역을 직접 대조하세요')
        try:
            record=reconcile(self.api,b)
            if any(r.get('closekey')==record['closekey'] for a in self.w.bots.values() for r in a['hist']):
                raise ClosePending('이미 반영된 종료 내역 · 중복 반영 차단')
        except HistoryDelay:
            b['closePending']=True
            if not self.w.defer(b,history=True):b['run']=False
            raise
        except ClosePending:
            b.pop('retryUntil',None)
            b.update(closePending=True,run=False)
            raise
        self.w.finish(b,record)
    def fixed_target(self):
        l=self.b['leg'];d=self.b['side']
        return D(l['boxTarget']) if l.get('boxTarget') else D(l['entry'])*(1+d*self.target)

    def profit_limit(self,mark):
        b=self.b
        leg=b['leg']
        check(leg.get('strategy')=='maker12','구형 보유 기록 · 지정가 익절 확인 필요')
        if leg.get('marketTPPending'):
            self.log('시장가 익절 요청 대조 중 · 중복 전송 차단');return
        if leg.get('take') or leg.get('addAt'):
            return
        before=livefees.identity(self.contract,leg)
        name='long' if b['side']==1 else 'short'
        if not self.current(leg,name):
            return
        if before!=livefees.identity(self.contract,leg):
            leg.pop('feeInfo',None)
            self.log('추가 체결 확인 · 변경된 평단과 비용으로 다음 순회 재검사')
            return
        check(mark and D(str(mark))>0,'익절 가격 확인 필요')
        self.post_tp(name,min_net_price=mark)

    def exit(self,msg):
        b=self.b;name='long' if b['side']==1 else 'short'
        if msg in ('CRSI 익절','익절'):
            return self.profit_limit(b['pos']['mark'])
        if b['leg'].get('strategy')=='maker12':
            if self.current(b['leg'],name):
                b['cause']=msg;self.w.store();self.flatten(name)
            return
        p=positions(self.api,self.contract)[name]
        check(D(p['size'])==D(b['leg']['n']) and D(p['entry_price'])==D(b['leg']['entry']),'종료 전 수량 불일치')
        b['cause']=msg;self.w.store();self.flatten(name)
def diagnosis(api,contract):
    check(re.fullmatch('[A-Z0-9]{1,24}_USDT',contract),'종목 확인 필요')
    if isinstance(api,Gate) and hasattr(api.local,'link'):api.local.link.reset()
    lines=[stamp(now())+' KST   ·   '+contract+'   ·   읽기 전용']
    for stage,path,call in [
        ('계좌 및 양방향 모드','/accounts',lambda:check_account(api('/accounts'))),
        ('롱·숏 조회','/dual_comp/positions/'+contract,lambda:positions(api,contract)),
        ('조건 주문 조회','/price_orders',lambda:api('/price_orders',status='open',contract=contract,limit=100)),
        ('일반 주문 조회','/orders',lambda:api('/orders',status='open',contract=contract))]:
        try:call()
        except Exception as exc:
            lines.append(stage+' 실패 · GET /api/v4/futures/usdt'+path)
            lines.append(explain(exc))
            if getattr(exc,'ref',''):lines.append('Gate 요청 ID  '+exc.ref)
            if '403' in str(exc) and 'IP_FORBIDDEN' not in str(exc):
                lines.append('사용 중인 API 키의 무기한 선물 권한과 계정 제한을 확인하세요.')
            if '403' in str(exc):lines.append('Gate 고객센터에 위 시각과 경로 및 오류 코드를 전달하세요.')
            break
        lines.append(stage+' 성공')
    else:lines.append('조회 검사 완료 · 주문 권한과 체결은 검사하지 않았습니다.')
    return '\n'.join(lines)
class Worker(QObject):
    posted=Signal(object)
    def __init__(self,mode):
        super().__init__();self.mode=mode;self.real=mode!='paper';self.api=Gate('live' if not self.real else mode)
        self.desktop=None
        self.peerLost=False
        self.galaxy=None
        self.feeCache=livefees.Cache()
        self.q=queue.Queue();self.cancel=threading.Event();self.ok=False;self.path=None;self.total=None;self.cache={};self.data=fresh();self.bots=self.data['bots'];self.fatal=False;self.relay=mobile.Relay(self);self.lastMobile=0;self.nextHistory=0;self.historyBusy=False
    def send(self,*args):
        if args[0] in ('stop','quit','pause') or args[0]=='remote' and args[1].get('action') in ('stop','stopAll'):self.cancel.set()
        self.q.put(args)
    def requestHistory(self):
        if self.historyBusy or not self.real or not self.ok:return
        self.historyBusy=True
        end=now();since=max(end-30*86400,min(end-600,self.data.get('closedAt',0)-600))
        self.nextHistory=time.monotonic()+60
        def read():
            try:
                api=Gate(self.mode,self.api.key,self.api.secret)
                try:
                    account=api('/accounts')
                    if self.path.stem==self.mode+'-'+str(int(account['user'])):
                        self.send('balance_sample',account,now())
                except Exception:
                    pass
                rows,skip=closed.fetch(api,since,end)
                self.send('closed_result',rows,skip,end,'')
            except Exception as e:self.send('closed_result',{},0,end,desc(e)[:80])
        threading.Thread(target=read,daemon=True).start()
    def phone(self):
        self.relay.last=time.monotonic()
        if self.relay.rec:
            try:self.relay.capture(self.bots,self.total,self.mode,closed.extras(self.data),self.data.get("closedAt"),self.data.get("closedError"))
            except Exception:self.relay.info('동기화 자료 확인 필요')
        self.lastMobile=time.monotonic()
    def snapshot(self):
        if self.ok and not self.fatal:self.phone()
        self.posted.emit(('view',copy.deepcopy(self.data),self.total,self.ok))
    def store(self):
        if not self.path:return
        try:persist(self.path,self.data)
        except Exception:
            self.fatal=True;self.cancel.set();raise RuntimeError('저장 실패 · 즉시 Gate 포지션을 확인하세요')
    def load(self,uid):
        path=HOME/(self.mode+'-'+str(int(uid))+'.json')
        self.data=json.loads(path.read_text(encoding='utf8')) if path.exists() else fresh();self.path=path
        self.bots=self.data['bots']
        for b in self.bots.values():
            b['run']=False;b['watch']=False;b.pop('retryUntil',None)
            b['note']='보유분 관리 재개 필요' if active(b) else b.get('stopReason','정지')
            if b.get('leg',{}).get('rest'):
                b['note']='Gate 2차 예약 즉시 확인 · 중지 버튼으로 예약 취소 및 보호 확인'
        self.ok=True
    def note(self,b,msg):
        if b and b.get('note')==msg:return
        if b:
            if not b.get('run') and b.get('leg') and ('신규 정지' in msg or '신규 진입 정지' in msg):
                b.setdefault('stopReason',msg)
            b['note']=msg
        self.data['log'].insert(0,stamp(now(),'%m/%d %H:%M:%S')+'   '+(title(b)+'   ' if b else '')+msg)
        del self.data['log'][150:]
    def allocated(self):
        return sum(b['c']['cap']+max(0,group_result(b,self.bots))*b['c']['compound'] for b in self.bots.values() if active(b))
    def losscheck(self,bal,reapply=False):
        g=self.data['guard'];t=day(now());cap=self.allocated()
        if cap<=0:
            if reapply:g['pendingApply']=True
            return not g.get('block')
        if g.get('date')!=t:g.clear();g.update(date=t,bal=bal)
        if self.data.get('lossMode')=='realized':
            pnl=math.fsum(float(r['net']) for bot in self.bots.values() for r in bot['hist'] if day(r['end'])==t)
        else:pnl=bal-g['bal']
        check(math.isfinite(pnl) and math.isfinite(cap) and .1<=self.data['daily']<=20,'손실 기준 확인 필요')
        limit=cap*self.data['daily']/100
        loss=max(0.,-pnl)
        before=bool(g.get('block'))
        pending=g.pop('pendingApply',False)
        hit=loss>=limit or math.isclose(loss,limit,rel_tol=1e-12,abs_tol=1e-12)
        g.update(cap=cap,limit=limit,loss=limit if hit and loss<limit else loss,block=hit or (before and not (reapply or pending)))
        if before!=g['block']:
            self.note(None,('일일 한도 차단' if hit else '일일 한도 재검사 통과')+f" · 손실 {loss:.4f} / {limit:.4f} USDT")
            if not hit:
                for bot in self.bots.values():
                    if bot.get('note')=='일일 손실 한도 도달':bot['note']='한도 재검사 통과 · 다음 신호 대기'
        return not g['block']
    def finish(self,b,r):
        b['hist'].append(r);throttle(b['c'],b,r['end'],r['net'])
        for k in ('leg','pos','signal','cause','closing','closePending'):b.pop(k,None)
        if b.get('continuous') and b.get('run') and b.get('watch'):
            b.pop('retryUntil',None)
            b.update(errors=0,firstCheck=False)
            if self.real:self.defer(b)
        suffix=' · 자동 감시 대기' if b.get('continuous') and b.get('run') else ''
        if not b.get('run') and b.get('stopReason'):suffix=' · '+b['stopReason']
        self.note(b,r['exit']+f"  {r['net']:+.5f} USDT"+suffix);self.store()
    def recheck(self,i):
        check(self.real and not self.fatal,'연결된 Gate 계좌 전용입니다.')
        check(not self.bots[i].get('run'),'선택한 봇만 중지한 뒤 다시 확인하세요.')
        b=self.bots[i];leg=b.get('leg') or {};pos=b.get('pos') or {};k=key(b)
        check(not leg.get('rest'),'2차 예약 상태 미확인 · 보유분 관리 및 Gate 확인')
        check(not leg.get('adding'),'분할 주문 결과 확인 필요')
        check(pos and pos.get('d') in (1,-1) and pos['d']==b.get('side'),'보유 방향 기록 불일치 · 기록 유지')
        phase=leg.get('phase')
        check(phase in ('active','protecting'),'진입 주문 체결 미확정 · 기록 유지')
        if phase=='protecting':
            # Recovery is read-only. Never invoke monitor/exit on a protection transition.
            check(leg.get('strategy')=='maker12' and not leg.get('take') and
                  all(leg.get(f) for f in ('opened','entry','n','wantedFilled')) and
                  pos.get('start') and pos.get('entry') and pos.get('contracts'),
                  '보호 주문 갱신 중단 · 체결 근거 부족 · 기록 유지')
            n=D(leg['wantedFilled'])
            check(n*pos['d']>0 and n==D(leg['n']) and
                  abs(n)==D(str(pos['contracts'])) and
                  float(leg['entry'])==float(pos['entry'])>0 and
                  abs(leg['opened']-pos['start'])<=15 and
                  0<=D(leg.get('added','0'))<abs(n),
                  '보호 주문 갱신 중단 · 로컬 체결 수량·가격·시간 불일치 · 기록 유지')
        a=self.api('/accounts');check_account(a)
        check(self.path.stem==self.mode+'-'+str(int(a['user'])),'계좌 불일치')
        def flat():
            ps=positions(self.api,k)
            check(all(D(p['size'])==0 for p in ps.values()),k+' 롱 또는 숏이 남아 있습니다. 기록 유지')
            for path,label in [('/orders','일반'),('/price_orders','조건')]:
                rows=self.api(path,contract=k,status='open',limit=100)
                check(isinstance(rows,list) and not rows,k+' '+label+' 주문이 남았거나 조회 불가 · 기록 유지')
        flat()
        try:r=reconcile(self.api,b,manual=True)
        except ClosePending as exc:
            b.update(closePending=True,run=False)
            self.note(b,str(exc))
            raise
        check(not any(h.get('closekey')==r['closekey'] for a in self.bots.values() for h in a['hist']),'이미 반영된 종료 기록입니다.')
        flat()
        persist(self.path.with_suffix('.before-sync-'+uuid.uuid4().hex+'.bak'),self.data)
        updated=copy.deepcopy(self.data);target=updated['bots'][i]
        target['hist'].append(r);throttle(target['c'],target,r['end'],r['net'])
        for field in ('leg','pos','signal','cause','closing','closePending'):target.pop(field,None)
        target.update(run=False,watch=False,note='정지 · Gate 종료 확인')
        persist(self.path,updated)
        b.clear();b.update(target)
        self.note(None,title(target)+' · 거래소 종료 확인 · 정지 유지')
        self.posted.emit(('synced',k+' 종료 확인 · 보유 기록을 정리했습니다. 봇은 정지 상태입니다.'))
    def link(self,host,path):
        check(self.real and self.ok and not self.galaxy,'실거래 또는 테스트넷 계좌를 연결하세요.')
        if self.desktop:
            check(not self.desktop.ready,'이미 PC가 주문을 담당합니다.')
            cfg=self.desktop.cfg
        else:
            check(not any(active(b) for b in self.bots.values()),'첫 연결 전 PC 봇을 모두 정지하세요.')
            cfg=json.loads(Path(path).read_text())
            check(cfg['account']==self.path.stem and set(cfg)=={'account','token','cert'},'연결 파일과 계좌를 확인하세요.')
            cfg.update(session=uuid.uuid4().hex,owned=False)
            persist(self.path.with_suffix('.before-pair'),self.data)
        cfg['host']=transfer.address(host)
        self.desktop=transfer.Desktop(self,cfg)
        self.desktop.save()
        self.desktop.claim()
    def command(self,cmd,*args):
        if cmd=='login':
            check(not self.ok,'이미 연결됨')
            pair,remember=args
            if pair is None:pair=json.loads(protect(keyfile(self.mode).read_bytes(),True))
            for s in pair:validate(s)
            check(pair[0]!=pair[1],'키와 시크릿을 구분하세요')
            a=Gate(self.mode,*pair);acc=a('/accounts');self.total=float(check_account(acc))
            self.api=a;self.load(acc['user'])
            equity.record(self.data,acc,now())
            if remember:save(keyfile(self.mode),protect(json.dumps(pair).encode()))
            if self.path.with_suffix('.paired').exists() and not self.galaxy:
                self.desktop=transfer.Desktop(self,{})
                cfg=json.loads(protect(self.path.with_suffix('.paired').read_bytes(),True))
                self.desktop=transfer.Desktop(self,cfg)
                self.desktop.claim()
            else:self.note(None,'계좌 연결 완료 · 신규 진입 꺼짐')
            return
        check(self.ok,'계좌 연결 필요')
        if cmd=='pair_pc':
            self.link(*args)
            return
        if self.desktop and not self.desktop.ready:
            check(cmd in ('probe','history','closed_result','balance_sample'),'갤럭시 연결 대기 · 설정에서 다시 연결하세요.')
        if cmd=='peer_action':
            action,received=args
            check(self.desktop and self.desktop.ready and time.monotonic()-received<10,'기기 명령 만료')
            check(action['action'] in ('start','stop','manage') and action['id'] in self.bots,'대상 확인 필요')
            self.command(action['action'],[action['id']],True)
            return
        if cmd=='recheck':return self.recheck(args[0])
        if cmd=='probe':
            check(self.real,'거래소 연결 전용입니다.')
            auto=len(args)>1 and args[1]
            if auto and any(active(b) for b in self.bots.values()):return
            self.posted.emit(('diag',diagnosis(self.api,args[0]),args[0],auto));return
        if cmd=='update':
            check(not any(active(b) for b in self.bots.values()),'운영 또는 보유 기록이 있습니다. Gate에서 이미 종료됐다면 내 봇 → 보유 기록 확인을 이용하세요.')
            self.posted.emit(('ready',args[0]))
            return
        if cmd=='history':self.requestHistory();return
        if cmd=='balance_sample':
            equity.record(self.data,*args)
            return
        if cmd=='closed_result':
            self.historyBusy=False
            rows,skip,end,err=args
            if not err:
                self.data.setdefault('closed',{}).update(rows)
                self.data['closedAt']=end
            self.data['closedError']=('조회 실패 · '+err if err else f'{skip}건 형식 확인 필요' if skip else '')
            return
        if cmd=='new':configbook(self.data,*args)
        if cmd=='daily':
            rate=float(args[0]);mode=args[1] if len(args)>1 else self.data.get('lossMode','balance')
            check(.1<=rate<=20 and mode in ('balance','realized'),'일일 기준 입력 오류')
            if self.real:self.total=float(check_account(self.api('/accounts')))
            previous=copy.deepcopy(self.data['guard']),self.data['daily'],self.data.get('lossMode','balance')
            self.data.update(daily=rate,lossMode=mode)
            try:self.losscheck(self.total if self.real else sum(result(b) for b in self.bots.values()),True)
            except Exception:
                self.data['guard'],self.data['daily'],self.data['lossMode']=previous
                raise
            self.note(None,'일일 기준 적용 '+str(rate)+'% · '+loss_status(self.data).replace('\n',' · '))
        if cmd=='restore':
            check(not any(active(b) for b in self.bots.values()),'보유·운영 중 복원 불가')
            data=json.loads(Path(args[0]).read_text(encoding='utf8'))
            check(data['source']==self.path.stem,'다른 환경 또는 계좌의 백업입니다.')
            for b in data['bots'].values():
                valid(b['c']);check(not active(b),'대기 상태 백업만 복원 가능')
            persist(self.path.with_suffix('.previous'),self.data)
            data.setdefault('closed',{}).update(self.data.get('closed',{}))
            data['closedAt']=min(self.data.get('closedAt',0),data.get('closedAt',0))
            data['guard']=self.data['guard'];self.data=data;self.bots=data['bots']
        if cmd=='start':
            check(not self.desktop or time.monotonic()-self.desktop.last<20,'갤럭시 동기화 지연')
            before=copy.deepcopy(self.bots)
            try:
                self.command('validated_start',*args)
                if self.data['guard'].get('date')==day(now()) and 'bal' in self.data['guard']:
                    self.losscheck(self.total if self.real else sum(result(b) for b in self.bots.values()))
            except Exception:
                self.data['bots']=self.bots=before
                self.note(None,'시작 검증 실패 · 요청한 봇은 시작되지 않았습니다')
                raise
        if cmd in ('validated_start','stop','pause','delete','manage'):
            if cmd in ('stop','pause'):
                for i in args[0]:
                    item=self.bots[i];item['run']=False;item.pop('retryUntil',None)
                    if item.get('leg',{}).get('rest'):item['watch']=True
                self.store()
            for i in args[0]:
                b=self.bots[i];c=b['c']
                if cmd=='delete':
                    check(not active(b),'중지하고 포지션 종료 후 삭제하세요');b['archive']=True
                elif cmd in ('stop','pause'):
                    b['run']=False
                    if b.get('leg',{}).get('rest'):
                        b['watch']=True
                        Broker(self,b).cancel_rest()
                    if cmd=='pause':b['watch']=False
                    self.note(b,'종료 관리 중' if active(b) and b.get('watch') else '정지')
                elif cmd=='manage':
                    b.update(run=False,watch=True);self.note(b,'보유분 관리 재개')
                else:
                    check(not b['archive'] and not b.get('run') and not active(b),'이미 운영 중이거나 보유분 관리 필요')
                    continuous=bool(getattr(self,'phoneSession',False) or (len(args)>1 and args[1] is True))
                    valid(c);exp=0 if continuous else period(c,now());check(not exp or exp>now(),'종료 시간을 다시 지정하세요')
                    if self.real:
                        check(all(a['c']['lev']==c['lev'] for a in self.bots.values() if active(a) and key(a)==key(b)),'같은 종목은 동일 배율만 사용 가능합니다.')
                        acc=self.api('/accounts');self.total=float(check_account(acc))
                        check(self.allocated()+c['cap']+max(0,group_result(b,self.bots))*c['compound']<=self.total,'합산 운용액이 잔고를 초과합니다.')
                        br=Broker(self,b);br.audit(positions(self.api,key(b)),br.pending())
                    b.pop('retryUntil',None)
                    b.pop('stopReason',None)
                    b.update(run=True,watch=True,continuous=continuous,expiry=exp,started=now(),errors=0,firstCheck=c.get('onStart') is True);self.note(b,'시세 확인 중')
        if cmd in ('stop','pause') and self.data['guard'].get('date')==day(now()) and 'bal' in self.data['guard']:
            self.losscheck(self.total if self.real else sum(result(b) for b in self.bots.values()))
    def fetch(self,k,fn,ttl):
        if k not in self.cache or now()-self.cache[k][0]>=ttl:self.cache[k]=(now(),fn())
        return self.cache[k][1]
    def defer(self,b,history=False):
        # Never re-enable a stopped bot. Keep the current run gated until verified.
        if not (self.real and b.get('run') and b.get('watch') and not self.fatal
                and not self.cancel.is_set() and not b.get('closing')):return False
        if history:
            l=b.get('leg') or {}
            if not b.get('pos') or l.get('phase')!='active' or any(l.get(k) for k in ('rest','adding','take','reserveAt')):return False
        elif b.get('leg') or b.get('pos'):return False
        deadline=b.setdefault('retryUntil',time.monotonic()+RECOVERY_SECONDS)
        if time.monotonic()>=deadline:
            if not (history and b.get('continuous') and b.get('closePending')):
                b.pop('retryUntil',None);return False
            b['retryUntil']=time.monotonic()+RECOVERY_SECONDS
        self.note(b,('종료 내역 반영 대기' if history else 'Gate 조회 복구 대기')+' · 신규 진입 보류 · 최대 120초')
        return True

    def read_error(self,b,e):
        if getattr(e,'retry_read',False) and self.defer(b):return
        b.pop('retryUntil',None);b['run']=False
        if b.get('closePending'):b['watch']=False
        self.note(b,explain(e)+' · 신규 진입 정지'+(' · Gate 미체결·보호 주문 즉시 확인' if b.get('leg') else ''))

    def verify_resume(self,b):
        check(self.ok and not self.fatal and b['run'] and b['watch'] and not b.get('closing'),'감시 재개 불가')
        check(not b.get('leg') and not b.get('pos') and not b.get('closePending'),'보유 상태 미확정')
        acc=self.api('/accounts');bal=float(check_account(acc))
        check(self.path.stem==self.mode+'-'+str(int(acc['user'])),'계좌 불일치')
        k=key(b)
        check(all(D(p['size'])==0 for p in positions(self.api,k).values()),'Gate 실제 잔량 확인 필요')
        for path in ('/orders','/price_orders'):
            rows=self.api(path,contract=k,status='open',limit=100)
            check(isinstance(rows,list) and not rows,'Gate 미체결·보호 주문 확인 필요')
        if not self.losscheck(bal) and b.get('continuous'):
            b.pop('retryUntil',None)
            self.note(b,'일일 손실 한도 도달')
            return
        check(self.losscheck(bal) and bal>=self.allocated(),'손실 한도 또는 배정액 확인 필요')
        check(not self.cancel.is_set() and time.monotonic()<b['retryUntil']
              and (not b.get('expiry') or now()<b['expiry']),'복구 기한 또는 운영 시간 종료')
        self.cache.clear();b.pop('retryUntil');b.update(firstCheck=False,errors=0)
        self.note(b,'계좌·잔량·미체결·손실 한도 확인 완료 · 다음 신호부터 감시')

    def cycle(self,b):
        c=b['c'];coin=key(b);t=now();step=intervals[c['tf']];cut=(t-3)//step*step
        br=Broker(self,b) if self.real else None
        if b.get('run') and b['expiry'] and t>=b['expiry']:
            b['run']=False;self.note(b,'운영 시간 종료')
            if active(b) and c['finish']:b['closing']=True
        if b.get('retryUntil'):
            if b['run'] and b.get('continuous') and b.get('closePending') and time.monotonic()>=b['retryUntil']:
                self.defer(b,history=True)
            if not b['run'] or time.monotonic()>=b['retryUntil']:
                b.pop('retryUntil');b['run']=False
                if b.get('closePending'):b['watch']=False
                self.note(b,'복구 중단 · 계좌 확인 후 다시 시작');return
            elif not b.get('leg'):
                try:self.verify_resume(b)
                except Exception as e:self.read_error(b,e)
                return
            else:
                # During a delayed close the only permitted recovery is read-only.
                try:
                    check(b.get('closePending'),'종료 대조 상태 확인 필요')
                    acc=self.api('/accounts');check_account(acc)
                    check(self.path.stem==self.mode+'-'+str(int(acc['user'])),'계좌 불일치')
                    k=key(b)
                    check(all(D(p['size'])==0 for p in positions(self.api,k).values()),'종료 대조 중 실제 잔량 발견')
                    for path in ('/orders','/price_orders'):
                        rows=self.api(path,contract=k,status='open',limit=100)
                        check(isinstance(rows,list) and not rows,'종료 대조 중 미체결·보호 주문 발견')
                    r=reconcile(self.api,b)
                    check(not any(x.get('closekey')==r['closekey'] for a in self.bots.values() for x in a['hist']),'종료 내역 중복')
                    self.finish(b,r)
                except HistoryDelay:
                    if not self.defer(b,history=True):b['run']=False
                except Exception as e:self.read_error(b,e)
                return
        if b.get('leg'):
            try:
                if not br.monitor():return
            except GateFailure as err:
                if 'GET /orders/' not in str(err) or '404 ORDER_NOT_FOUND' not in str(err) or not b.get('leg',{}).get('take'):raise
                leg=b['leg']
                if (b.get('continuous') and b.get('run') and b.get('watch') and
                    leg.get('phase')=='active' and leg.get('strategy')=='maker12' and
                    not any(leg.get(k) for k in ('rest','adding','reserveAt','marketTPPending')) and
                    leg['take'].get('id') and ('GET /orders/'+str(leg['take']['id'])+' HTTP 404') in str(err)):
                    # A missing historical TP is not proof of a fill. Only read until reconciled.
                    k=key(b)
                    acc=self.api('/accounts');check_account(acc)
                    check(self.path.stem==self.mode+'-'+str(int(acc['user'])),'계좌 불일치')
                    check(all(D(p['size'])==0 for p in positions(self.api,k).values()),'익절 조회 실패 · 잔량 확인 필요')
                    for path in ('/orders','/price_orders'):
                        rows=self.api(path,contract=k,status='open',limit=100)
                        check(isinstance(rows,list) and not rows,'익절 조회 실패 · 주문 확인 필요')
                    leg['missingTake']=leg.pop('take')
                    b['closePending']=True
                    if not self.defer(b,history=True):b['run']=False
                    self.store();return
                b['run']=False
                self.note(b,'익절 주문 조회 404 · 신규 정지 · 거래소 보유 기록 대조')
                self.recheck(next(i for i,item in self.bots.items() if item is b))
                return
        p=b.get('pos')
        if not p and not b['run']:return
        if not p and self.peer_blocked():
            self.note(b,'갤럭시 연결 지연 · 신규 진입 보류');return
        if p and br:
            msg='예약 종료' if b.get('closing') else discretionary(c,p,t,p['mark'])
            if msg:br.exit(msg);return
        m=self.fetch(coin,lambda:self.api('/contracts/'+coin,public=True),4)
        px=float(m['last_price']);mark=float(m['mark_price']);b.update(px=px,seen=t)
        if p and not br:
            p['mark']=mark;delta=p['d']*(mark/p['entry']-1)
            if p.get('boxLevels'):
                sl,tp=p['boxLevels']
                msg='손절' if (mark-sl)*p['d']<=0 else '익절' if (mark-tp)*p['d']>=0 else discretionary(c,p,t,mark)
                if msg:self.finish(b,settle(p,t,tp if msg=='익절' else px*(1-p['d']*.00025),msg,maker=.0002,market_tp=False));return
            if p.get('split') and delta<=-value(c,'sl') and b['run'] and not b.get('closing') and not self.data['guard'].get('block') and delta>-1.5*value(c,'sl'):
                add=p['qty']/(1-p['d']*value(c,'sl'))
                p.update(addCost=mark*add,split=False,entry=(p['entry']*p['qty']+mark*add)/(p['qty']+add),qty=p['qty']+add,best=0.)
                delta=p['d']*(mark/p['entry']-1)
            msg=None if p.get('boxLevels') else '손절' if delta<=-value(c,'sl') else '익절' if not is_crsi(c) and delta>=value(c,'tp') else '예약 종료' if b.get('closing') else discretionary(c,p,t,mark)
            if msg:
                price=p['entry']*(1+p['d']*value(c,'tp')) if msg=='익절' else px*(1-p['d']*.00025)
                self.finish(b,settle(p,t,price,msg,maker=.0002,market_tp=False));return
        first=b.pop('firstCheck',False) and b['run'] and not p and 0<=t-b['started']<=45
        instant=is_crsi(c)
        if instant:cut=t//step*step
        if first:cut=t//step*step
        if not instant and not first and b.get('last',0)>=cut:return
        def candles():
            rows=sorted(candle(x) for x in self.api('/candlesticks',public=True,interval=c['tf'],contract=coin,limit=510) if int(x['t'])<cut)[-500:]
            check(len(rows)==500 and all(x[0]==cut-(500-i)*step for i,x in enumerate(rows)),'시세 지연 또는 누락')
            return rows
        rows=self.fetch((coin,c['tf'],cut),candles,step)
        if instant:
            if now()//step*step!=cut or now()-t>12:return
            series=[row[4] for row in rows]+[px]
            score=list(crsi_series(series))[-1][1]
            z=crsi_signal(c,score,px);d=z[0]
            b.update(last=cut,rsi=score,values=[score],prices=[[x[0]+step,x[4]] for x in rows[-119:]]+[[t,px]])
            if p:
                if br:
                    rates=self.feeCache.quote(self.api,coin,b)
                    net,info=livefees.estimate(b,mark,rates)
                    b['leg']['feeInfo']=info
                else:net=crsi_estimated_net(p,mark,c.get('crFee',.075)/100,c.get('crSlip',.025)/100)
                msg=crsi_exit(c,p,score,mark,net=net)
                if msg:
                    if br:
                        br.profit_limit(mark)
                    else:self.finish(b,settle(p,t,mark,msg,c.get('crFee',.075)/100,maker=.0002,market_tp=False))
                elif not br or not b['leg'].get('take'):self.note(b,f'CRSI 익절 대기 · 예상 순손익 {net:+.4f} USDT')
                return
            if b.get('attemptCut',-1)>=cut:return
            if not d:
                self.note(b,'CRSI 실시간 감시 · 기준 대기');return
        else:
            z=list(features(dict(c,edge=False) if first else c,rows))[-1][1];d=z[0];b.update(last=cut,rsi=z[1],values=z[5],prices=[[x[0]+step,x[4]] for x in rows[-120:]])
        if p:
            msg=discretionary(c,p,t,mark,z)
            if msg:
                if br:br.exit(msg)
                else:self.finish(b,settle(p,t,px*(1-p['d']*.00025),msg,maker=.0002))
            elif not (b.get('leg',{}).get('strategy')=='maker12' and not b['leg'].get('take')):self.note(b,'보유 중 · 종료 조건 감시')
            return
        if not d:
            reasons=[]
            for k,tag in [('L','롱'),('S','숏')]:
                if c['direction']==(2 if k=='L' else 1):continue
                reasons.append(tag+' '+', '.join(f'{metrics[j]} {z[5][j]:.4g} / {v:g} {ops[o]}' for j,o,v in c[k][:2]))
            self.note(b,z[4]+' · '+' · '.join(reasons));return
        if is_patrick(c):
            if not patrick.levels(c,z,px):self.note(b,'박스 손절 한도 또는 목표 이탈');return
            if c['delta']:
                stats=self.api('/contract_stats',public=True,contract=coin,interval=c['tf'],limit=10)
                if not patrick.delta_ok(c,stats,cut-2*step,d):
                    self.note(b,'직전 봉 Gate 델타 불일치 또는 누락');return
        if not instant or b.get('signalCut')!=cut:
            b['signals']=b.get('signals',0)+1
            if instant:b['signalCut']=cut
        if first:
            if now()//step*step!=cut or not 0<=now()-b['started']<=45:
                self.note(b,'시작 검사 지연 · 다음 마감 대기');return
            if b.get('attemptCut')==cut:
                self.note(b,'같은 마감 봉 주문 재시도 제외');return
            self.note(b,'시작 조건 충족 · '+('롱' if d>0 else '숏')+f' RSI {z[1]:.2f}')
        elif not instant and (cut<b['started'] or now()-cut>45):self.note(b,'시작 전 또는 지연 신호 제외');return
        if t<b.get('cool',0):self.note(b,'재진입 대기 '+stamp(b['cool'],'%H:%M'));return
        if self.peer_blocked():return
        if conflict(b,self.bots.values(),d):self.note(b,'같은 방향을 다른 봇이 보유');return
        if not b.get('continuous') and c['limit'] and sum(day(r['start'])==day(t) for r in b['hist'])>=c['limit']:self.note(b,'일일 횟수 도달');return
        net=group_result(b,self.bots);amt=c['cap']+(net if c['compound'] else 0.)
        if amt<=0:self.note(b,'운용금 소진');b['run']=False;return
        if self.cancel.is_set():return
        if br:
            check(not any(x.get('leg') and not x.get('watch') for x in self.bots.values()),'기존 포지션 관리 재개 필요')
            self.total=float(check_account(self.api('/accounts')))
            if not self.losscheck(self.total):self.note(b,'일일 손실 한도 도달');return
            b['attemptCut']=cut;self.store()
            br.open(z,t if instant else b['started'] if first else cut,amt,m)
        else:
            if not self.losscheck(sum(result(a) for a in self.bots.values())):self.note(b,'일일 손실 한도 도달');return
            b['attemptCut']=cut
            e=px;b['pos']=newpos(c,z,t,e,size(c,net)/e)
            if c.get('splitEntry'):b['pos'].update(split=True,qty=b['pos']['qty']/2)
        if b.get('pos'):self.note(b,('롱' if d>0 else '숏')+' 진입 · '+reason(c,z));self.store()
    def remote(self,c,approved=False):
        check(self.relay.rec and mobile.valid_cmd(c,self.relay.session,now()),'원격 요청 만료')
        if c['action']=='stopAll':
            ids=[i for i,b in self.bots.items() if b['run'] or b.get('leg',{}).get('rest')]
        else:
            ids=[c['bot']];check(ids[0] in self.bots and not self.bots[ids[0]]['archive'],'대상 봇 없음')
        if c['action']=='start':
            check(approved is True and self.relay.pending_start==c['id'] and self.relay.q.empty(),'PC 승인 또는 유효 요청 필요')
            self.relay.pending_start=None
            self.command('start',ids)
        elif c['action']=='resume':
            b=self.bots[ids[0]];cfg=b['c']
            def permitted():
                return (self.relay.rec and self.relay.rec.get('resume') is True and self.relay.pending_start==c['id']
                    and not self.relay.done.is_set() and self.relay.q.empty() and mobile.valid_cmd(c,self.relay.session,now())
                    and b.get('started') and c.get('mode')==self.mode and c.get('coin')==cfg['coin']
                    and c.get('cap')==cfg['cap'] and c.get('lev')==cfg['lev'] and not self.fatal)
            check(permitted(),'모바일 재개 권한 또는 설정 확인 필요')
            check(self.data['guard'].get('date')!=day(now()) or not self.data['guard'].get('block'),'손실 한도 도달')
            self.command('start',ids)
            try:
                check(permitted() and self.losscheck(self.total if self.real else sum(result(a) for a in self.bots.values())),'재개 조건 만료')
            except Exception:
                b['run']=False;b['watch']=False;self.note(b,'모바일 재개 취소');raise
            self.relay.pending_start=None;self.note(b,'모바일에서 감시 재개')
        else:self.command('stop',ids)
        self.store();self.phone()
        self.relay.ack(c,'감시 시작 확인' if c['action'] in ('start','resume') else '신규 진입 중지 확인')
    def peer_blocked(self):
        return bool(self.desktop and (not self.desktop.ready or time.monotonic()-self.desktop.last>20))

    def sync_peer_state(self):
        lost=self.peer_blocked()
        if lost==self.peerLost:return False
        self.peerLost=lost
        for b in self.bots.values():
            if b.get('run'):
                self.note(b,'갤럭시 연결 지연 · 신규 진입 보류 · 보유 관리 유지' if lost else
                          '갤럭시 연결 복구 · 주문 전 계좌·손실 한도 재확인')
        if not lost:self.cache.clear()
        return True

    def loop(self):
        if not self.real:
            try:self.load(0)
            except Exception:self.fatal=True;self.posted.emit(('error','데이터 읽기 실패 · 원본을 확인하세요'))
        if self.ok:self.relay.start(self.path)
        self.snapshot();due=0
        while True:
            try:
                cmd=self.q.get(timeout=.4)
                if cmd[0]=='ownership':
                    try:
                        check(self.galaxy and time.monotonic()<cmd[3],'인계 만료')
                        result=self.galaxy.transition(cmd[1])
                    except Exception:result={'error':True}
                    cmd[2].put(result)
                    continue
                if self.galaxy and self.galaxy.remote and cmd[0]!='quit':
                    self.posted.emit(('handled',))
                    continue
                if cmd[0]=='quit':
                    if self.desktop and self.desktop.ready:
                        try:
                            check(not self.fatal,'저장 오류')
                            self.desktop.release()
                        except Exception:
                            self.posted.emit(('transferFailed',))
                            continue
                        self.relay.done.set();self.relay.wake.set();self.posted.emit(('quit',));return
                    if not self.desktop and any(b.get('leg',{}).get('rest') for b in self.bots.values()):
                        self.posted.emit(('quitBlocked',));continue
                    self.relay.done.set();self.relay.wake.set();self.posted.emit(('quit',));return
                if self.fatal:continue
                if cmd[0]=='remote':
                    try:self.remote(*cmd[1:])
                    except Exception:self.relay.ack(cmd[1],'실행 실패 · PC 확인')
                    self.snapshot();continue
                self.command(*cmd)
                if cmd[0]=='login' and self.ok:self.relay.start(self.path)
                if cmd[0] not in ('probe','update'):self.store()
                self.snapshot()
            except queue.Empty:pass
            except Exception as e:
                self.posted.emit(('error',explain(e)));self.snapshot()
            if self.galaxy and self.galaxy.remote:continue
            if self.desktop:
                if not self.desktop.ready:continue
                self.desktop.sync()
                if self.sync_peer_state():self.snapshot()
            if self.ok and self.real and not self.fatal and time.monotonic()>=self.nextHistory:self.requestHistory()
            if self.ok and not self.fatal and time.monotonic()-self.lastMobile>5:self.phone()
            if self.fatal or not self.ok or now()<due:continue
            self.cancel.clear()
            if not self.q.empty():continue
            due=now()+(2 if any(x.get('leg',{}).get('rest') for x in self.bots.values()) else 6)
            watching=[b for b in self.bots.values() if active(b) and b.get('watch')]
            if not watching:continue
            if self.real:
                try:
                    acc=self.api('/accounts')
                    self.total=float(check_account(acc))
                    equity.record(self.data,acc,now())
                    self.losscheck(self.total)
                except Exception as e:
                    for b in watching:self.read_error(b,e)
                    watching=[b for b in watching if b.get('leg') and not b.get('closePending')]
            else:self.losscheck(sum(result(a) for a in self.bots.values()))
            for b in sorted(watching,key=lambda x:not bool(x.get('leg'))):
                if self.cancel.is_set() or self.fatal:break
                try:
                    self.cycle(b);b['errors']=0
                    if b.get('run') and b.get('leg',{}).get('stopCheck'):due=min(due,now()+1)
                except HistoryDelay as e:
                    if not b.get('run') or not b.get('retryUntil'):
                        b['run']=False;self.note(b,str(e)+' · 신규 정지')
                except ClosePending as e:
                    b['run']=False;self.note(b,str(e))
                except Exception as e:
                    if getattr(e,'retry_read',False) or isinstance(e,GateFailure):
                        self.read_error(b,e);continue
                    b['errors']=b.get('errors',0)+1
                    if b['errors']>=3 or b.get('leg'):b['run']=False
                    self.note(b,explain(e)+(' · 신규 정지' if not b['run'] else '')+(' · Gate 미체결·보호 주문 즉시 확인' if b.get('leg') else ''))
            self.cache={k:v for k,v in self.cache.items() if now()-v[0]<120}
            try:self.store()
            except Exception as e:self.posted.emit(('error',explain(e)))
            self.snapshot()
