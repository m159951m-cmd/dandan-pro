"""Post-only orders for classic dual mode. No retry of an ambiguous entry."""
from bot import *
from rules import is_patrick,is_crsi

def post_only_rejected(exc):
    # Only a definitive rejection from the POST itself. Ambiguous failures stay pending.
    msg=str(exc).upper()
    return msg in ('POC_FILL_IMMEDIATELY',
                    'GATE POST /ORDERS HTTP 400 POC_FILL_IMMEDIATELY',
                    'GATE POST /ORDERS HTTP 400 ORDER_POC_IMMEDIATE')

def book(api,contract):
    ob=api('/order_book',public=True,contract=contract,limit=5)
    bid,ask=D(ob['bids'][0]['p']),D(ob['asks'][0]['p'])
    require(0<bid<ask,'호가 조회 확인 필요')
    return bid,ask

def orderid(o):
    i=int(o['id']);require(i>0,'주문 ID 오류')
    return str(i)

def amount(o):return abs(D(o['size']))-abs(D(o['left']))

def verify(o,contract,text,n,price,reduce,tif="poc"):
    require(o.get('contract')==contract and o.get('text')==text and o.get('tif')==tif
            and D(o['size'])==n and D(o['price'])==D(price) and 0<=amount(o)<=abs(n)
            and o.get('status') in ('open','finished') and
            o.get('is_reduce_only',o.get('reduce_only',False)) is reduce,'메이커 주문 대조 실패 · Gate 확인')
    return o

class Maker:
    def cancel_owned(self,oid,verify_order):
        path='/orders/'+oid
        try:o=self.api(path,'DELETE')
        except Exception:o=self.api(path)
        verify_order(o)
        if o['status']!='finished':o=verify_order(self.api(path))
        require(o['status']=='finished','주문 취소 미확정 · Gate 직접 확인')
        return o

    def enter(self,n,limit,dist,tick):
        side=1 if n>0 else -1;name='long' if n>0 else 'short'
        l=self.s[name];require(not l.get('phase'),'중복 진입 차단')
        token='t-dp'+uuid.uuid4().hex[:20]
        l.update(phase='posting',strategy='maker12',ids=[],wanted=str(n),n=str(n),tick=str(tick),
                 opened=int(time.time()),token=token,limit=limit)
        fok=self.b['c'].get('fullEntry') is True
        l['entryTif']='fok' if fok else 'poc'
        if dist:l.update(second=str(dist),reserveMode=True)
        self.save()
        if fok:self.log('%s 1차 전량 지정가 FOK · 테이커',name)
        else:self.log('%s 진입 Post Only · 최대 %s초',name,self.b['c'].get('wait',3))
        deadline=time.monotonic()+self.b['c'].get('wait',3)
        try:
            o=self.api('/orders','POST',dict(contract=self.contract,size=format(n,'f'),price=limit,tif=l['entryTif'],
                                             reduce_only=False,text=token))
        except GateFailure as exc:
            if not fok and post_only_rejected(exc):
                l.clear();self.save();self.log('Post Only 즉시체결 거절 · 시장가 전환 없이 다음 신호 대기');return
            raise
        self.resolve_entry(l,name,o,deadline)

    def resolve_entry(self,l,name,o=None,deadline=0):
        n=D(l['wanted']);token=l['token']
        def verify_o(x):return verify(x,self.contract,token,n,l['limit'],False,l.get('entryTif','poc'))
        if o is None:o=self.api('/orders/'+l.get('order',token))
        oid=orderid(o)
        require(l.get('order',oid)==oid and o.get('text')==token and o.get('contract')==self.contract,'진입 주문 불일치')
        l['order']=oid
        try:
            self.save();verify_o(o)
            while o['status']=='open' and not amount(o) and time.monotonic()<deadline:
                if self.w.desktop:
                    self.w.desktop.sync()
                    if self.w.peer_blocked():break
                if self.w.cancel.wait(min(.45,max(0,deadline-time.monotonic()))):break
                if self.b.get('expiry') and time.time()>=self.b['expiry']:break
                o=verify_o(self.api('/orders/'+oid))
        finally:
            if o.get('status')!='finished':o=self.cancel_owned(oid,verify_o)
        self.finish_entry(l,name,verify_o(o))

    def finish_entry(self,l,name,o):
        require(o['status']=='finished','진입 종료 미확인')
        d=1 if name=='long' else -1;filled=amount(o)
        fok=l.get('entryTif')=='fok'
        if not filled:
            require(not D(positions(self.api,self.contract)[name]['size']),'외부 수량 확인')
            l.clear();self.save();self.log('FOK 미체결 · 전량 취소' if fok else 'Post Only 미체결 · 시장가 전환 없음');return
        p=positions(self.api,self.contract)[name]
        px=D(p['entry_price'])
        valid_price=(px>0 and (px-D(l['limit']))*d<=0) if fok else px==D(l['limit'])
        require(D(p['size'])==d*filled and valid_price,'수량·체결가 불일치 · Gate 직접 확인')
        l['firstPrice']=str(px)
        entry=D(p['entry_price']);tick=D(l['tick'])
        l.update(phase='protecting',wantedFilled=str(d*filled),entry=str(entry),n=str(d*filled))
        try:
            require(isolated(p,self.leverage),'격리 배율 불일치')
            self.save()
            sl=rounded(entry*(1-d*self.stop),tick,d>0)
            if is_patrick(self.b['c']):
                import patrick
                lv=patrick.levels(self.b['c'],self.b['signal'],float(entry))
                require(lv,'박스 손절 범위 확인')
                sl=rounded(D(str(lv[0])),tick,d>0);l['boxTarget']=str(lv[1])
            require((entry-D(sl))*d>0,'손절 호가 단위 오류')
            if l.get('second') and filled==abs(D(l['wanted'])):
                q=D(l['second'])
                avg=(entry*filled+D(sl)*q)/(filled+q)
                emergency=rounded(avg*(1-d*self.stop),tick,d>0)
                require((D(sl)-D(emergency))*d>0,'분할 손절 호가 간격 부족')
                l['reserveAt' if l.get('reserveMode') else 'addAt']=sl;sl=emergency
            l['sl']=sl
            stop=self.api('/price_orders','POST',trigger(d,sl,True,self.contract))
            l['ids']=[orderid(stop)]
            self.save()
            require(self.has_stop(name,self.pending()),'손절 등록 확인 실패')
            l['phase']='active';self.save()
        except Exception:
            cur=positions(self.api,self.contract)[name]
            if D(cur['size'])==d*filled and D(cur['entry_price'])==entry:
                self.b['cause']='손절 등록 실패';self.flatten(name)
            raise
        self.rebuild()
        self.log('%s 체결 %s계약 · 손절 등록 완료','FOK' if fok else '메이커',filled)
        if l.get('reserveAt'):
            self.reserve(l,name,d)
            if l.get('phase')!='active':return
        elif l.get('second'):
            self.log('1차 부분 체결 %s / %s계약 · 추가 예약 없이 최초 손절 유지',filled,abs(D(l['wanted'])))
        self.post_tp(name)

    def has_stop(self,name,orders,expected_price=None):
        l=self.s[name]
        if len(l['ids'])!=1:return False
        oid=l['ids'][0]
        a=orders.get(oid,{})
        initial=a.get('initial') or {};t=a.get('trigger') or {}
        # Gate auto_size is write-only. order_type must independently prove full close and side.
        return (str(a.get('id'))==oid and str(a.get('id_string',oid))==oid
                and a.get('status','open')=='open'
                and a.get('order_type')=='close-'+name+'-position'
                and initial.get('contract')==self.contract
                and initial.get('auto_size','close_'+name)=='close_'+name
                and D(str(initial.get('price','-1')))==0
                and D(str(initial.get('size',initial.get('amount','-1'))))==0
                and D(str(initial.get('amount','0')))==0
                and str(t.get('strategy_type',0))=='0'
                and D(t.get('price','0'))==D(l['sl'] if expected_price is None else expected_price)
                and str(t.get('rule'))==('2' if name=='long' else '1')
                and str(t.get('price_type'))=='1')

    def sync_stop(self,l,name,p,orders):
        # Only adopt a verified price-only edit of our own full-close order.
        if not isolated(p,self.leverage) or len(l.get('ids',[]))!=1:return False
        if self.has_stop(name,orders):return True
        a=orders.get(l['ids'][0],{})
        price=D(str((a.get('trigger') or {}).get('price','0')))
        d=1 if name=='long' else -1
        if not (price.is_finite() and price>0 and price%D(l['tick'])==0
                and (D(p['mark_price'])-price)*d>0 and D(p['size'])*d>0
                and D(p['entry_price'])==D(l['entry']) and abs(D(p['size']))<=abs(D(l['n']))
                and self.has_stop(name,orders,price)):return False
        l['sl']=format(price,'f')
        if D(l.get('localSL','0'))!=price:l['manualSL']=True
        l.pop('localSL',None)
        self.save()
        self.log('Gate 손절가 변경 반영 · %s · 보유 유지',price)
        return True

    def post_tp(self,name,min_net_price=None):
        if is_crsi(self.b['c']) and min_net_price is None:return
        l=self.s[name];d=1 if name=='long' else -1
        require(l['phase']=='active' and not l.get('take'),'익절 주문 중복 차단')
        tick=D(l['tick']);tar=D(l['entry'])*(1+d*self.target)
        bid,ask=book(self.api,self.contract)
        if l.get('boxTarget'):tar=D(l['boxTarget'])
        if min_net_price is not None:tar=D(str(min_net_price))
        price=rounded(max(tar,ask) if d>0 else min(tar,bid),tick,d>0)
        require(D(price)>0,'익절 호가 오류')
        p=positions(self.api,self.contract)[name]
        if not D(p['size']):return
        require(D(p['size'])==D(l['n']) and D(p['entry_price'])==D(l['entry']),'익절 전 수량 확인')
        token='t-tp'+uuid.uuid4().hex[:20]
        l['take']=dict(token=token,price=price);l['attempts']=l.get('attempts',0)+1
        self.save()
        try:
            o=self.api('/orders','POST',dict(contract=self.contract,size=format(-D(l['n']),'f'),price=price,
                          text=token,reduce_only=True,tif='poc'))
        except GateFailure as exc:
            if post_only_rejected(exc):
                l.pop('take');self.save();self.log('익절 Post Only 거절 · 다음 순회에 재확인');return
            raise
        self.track_tp(l,o)
        self.log('익절 Post Only %s · 손절 시장가 %s',price,l['sl']) if l.get('take') else self.log('익절 주문 종료 · 체결 대조 대기')

    def track_tp(self,l,o=None,cancel=False):
        a=l['take']
        def check_order(x):
            verify(x,self.contract,a['token'],-D(l['n']),a['price'],True)
            require(orderid(x)==a.get('id',orderid(x)),'익절 ID 불일치')
            return x
        if o is None:o=self.api('/orders/'+a.get('id',a['token']))
        check_order(o)
        if 'id' not in a:a['id']=orderid(o);self.save()
        if cancel and o['status']=='open':o=self.cancel_owned(a['id'],check_order)
        if o['status']=='finished':
            if amount(o)>0 and self.b.get('pos'):
                kind='지정가 Post Only' if amount(o)==abs(D(l['n'])) else '지정가 부분 체결 · 잔여 확인'
                self.b['pos'].update(exitType=kind,exitOrder=a['id'])
                self.log('익절 지정가 체결 · 주문 %s · %s계약',a['id'],amount(o))
            l['closedTP']=str(D(l.get('closedTP','0'))+amount(o))
            l.pop('take')
            if amount(o)<abs(D(l['n'])):
                l['n']=str((abs(D(l['n']))-amount(o))*(1 if D(l['n'])>0 else -1))
            self.save()
        return o

    def current(self,l,name):
        if l.get('rest'):self.cancel_rest()
        if l.get('take'):self.track_tp(l,cancel=True)
        p=positions(self.api,self.contract)[name]
        if not D(p['size']):return False
        require(abs(D(p['size']))==abs(D(l['wantedFilled']))-D(l.get('closedTP','0')) and
                D(p['size'])*D(l['n'])>0 and D(p['entry_price'])==D(l['entry']),'종료 전 실제 보유분 대조 실패')
        return True

    def allowed_rest(self):
        b=self.b
        return (b.get('run') and not self.w.peer_blocked() and not b.get('closing') and not self.w.cancel.is_set()
                and not self.w.data['guard'].get('block')
                and (not b.get('expiry') or time.time()<b['expiry']))

    def reserve(self,l,name,d):
        # Persist the intent before POST. Even on a lost response never resend.
        at=l['reserveAt']
        if not self.allowed_rest():
            self.tighten(l,name,d);return
        p=positions(self.api,self.contract)[name]
        if not D(p['size']):return
        require(D(p['size'])==D(l['n']) and D(p['entry_price'])==D(l['entry'])
                and isolated(p,self.leverage) and self.has_stop(name,self.pending()),'2차 예약 전 보호·수량 확인 필요')
        if not self.allowed_rest() or d*(D(p['mark_price'])-D(l['sl']))<=0:
            self.tighten(l,name,d);return
        body=dict(contract=self.contract,size=format(d*D(l['second']),'f'),price=at,tif='gtc',
                  reduce_only=False,text='t-add'+uuid.uuid4().hex[:20])
        l['rest']=body.copy();self.save()
        try:o=self.api('/orders','POST',body)
        except GateFailure as e:
            if 'HTTP 400 ' in str(e) or 'HTTP 422 ' in str(e):
                l.pop('rest');self.b['run']=False;self.tighten(l,name,d)
            raise
        self.sync_rest(l,name,o=o)
        if l.get('rest'):self.log('2차 지정가 예약 확인 · %s계약 @ %s',l['second'],at)

    def cancel_rest(self):
        self.sync_rest(self.b['leg'],'long' if self.b['side']==1 else 'short',cancel=True)

    def sync_rest(self,l,name,o=None,cancel=False):
        a=l['rest'];d=1 if name=='long' else -1
        def match(x):
            require(x['contract']==self.contract and x['text']==a['text'] and x['tif']=='gtc'
                    and orderid(x)==a.get('id',orderid(x)) and D(x['size'])==D(a['size'])==d*D(l['second'])
                    and D(x['price'])==D(a['price'])==D(l['reserveAt'])
                    and x.get('is_reduce_only',x.get('reduce_only',False)) is False
                    and x['status'] in ('open','finished') and 0<=amount(x)<=abs(D(a['size'])),
                    '2차 지정가 대조 실패 · Gate 확인')
            return x
        if o is None:o=self.api('/orders/'+a.get('id',a['text']))
        match(o)
        if not a.get('id'):a['id']=orderid(o);self.save()
        if o['status']=='open' and not amount(o) and not cancel and self.allowed_rest():
            p=positions(self.api,self.contract)[name]
            if (D(p['size'])==D(l['n']) and D(p['entry_price'])==D(l['entry'])
                    and self.sync_stop(l,name,p,self.pending())
                    and (D(l['reserveAt'])-D(l['sl']))*d>0
                    and (D(p['mark_price'])-D(l['sl']))*d>0):
                return
        if o['status']=='open':o=self.cancel_owned(a['id'],match)
        q=amount(o)
        if l.get('take'):self.track_tp(l,cancel=True)
        p=positions(self.api,self.contract)[name]
        n=D(l['n'])+d*q
        if not D(p['size']):
            if q and D(o.get('fill_price') or '0')>0 and not D(l.get('closedTP','0')):
                total=abs(D(l['n']))+q
                avg=(D(l['entry'])*abs(D(l['n']))+D(o['fill_price'])*q)/total
                l['entry']=str(avg)
                self.b['pos'].update(entry=float(avg),contracts=float(total),qty=float(total)*self.b['unit'],remain=0.)
            l.pop('rest');l.pop('reserveAt');l['restDone']=str(q)
            if q:
                l['added']=str(q);l['wantedFilled']=str(D(l['wantedFilled'])+d*q)
            self.save();return
        if q and D(p['size'])==d*q and (not self.has_stop(name,self.pending()) or
                D(l.get('closedTP',0))==abs(D(l['wantedFilled']))):
            self.b['run']=False
            self.b['cause']='종료와 2차 체결 겹침'
            self.flatten(name)
            raise RuntimeError('종료와 2차 체결 겹침 · 잔량 청산 확인, Gate 내역 확인 필요')
        require(D(p['size'])==n and D(p['entry_price'])>0 and
                (q or D(p['entry_price'])==D(l['entry'])),'2차 체결·실제 수량 확인 필요')
        if q:
            l.update(added=str(q),addOrder=a['id'],entry=str(p['entry_price']),n=str(n),
                     wantedFilled=str(D(l['wantedFilled'])+d*q))
            volume=abs(float(l['wantedFilled']))
            self.b['pos'].update(entry=float(l['entry']),qty=volume*self.b['unit'],
                remain=float(abs(n))*self.b['unit'],contracts=volume,best=0.,mark=float(p['mark_price']))
        l.pop('rest')
        self.tighten(l,name,d)
        self.log('2차 %s / %s계약 · 평단 %s · 손절 %s',q,l['second'],l['entry'],l['sl'])

    def tighten(self,l,name,d):
        l.pop('reserveAt',None)
        l.update(restDone=l.get('added','0'),attempts=0,phase='protecting')
        self.save()
        p=positions(self.api,self.contract)[name]
        if not D(p['size']):return
        require(D(p['size'])==D(l['n']) and D(p['entry_price'])==D(l['entry']),'손절 변경 전 수량 확인')
        old=l['ids'][0];entry=D(l['entry'])
        self.refresh_stop(l,name,d,p,old,entry)

    def watch_maker(self,l,name):
        if l.get('rest'):
            self.sync_rest(l,name)
        elif l.get('reserveAt'):
            # Interrupted before submission. Do not create a late entry.
            self.tighten(l,name,1 if name=='long' else -1)
        if l.get('adding'):
            self.resolve_add(l,name)
            return False
        if l['phase']=='posting':
            self.resolve_entry(l,name)
            return False
        self.rebuild()
        p=positions(self.api,self.contract)[name];orders=self.pending()
        # A closing fill can land between these two GETs. Never infer a fill
        # from a disappearing stop, and do not submit orders during this check.
        if (D(p['size']) and not orders and l['phase']=='active' and len(l.get('ids',[]))==1
                and l.get('take',{}).get('id') and isolated(p,self.leverage)
                and D(p['size'])==D(l['n']) and D(p['entry_price'])==D(l['entry'])
                and not any(l.get(k) for k in ('rest','adding','reserveAt','addAt','pendingSL','marketTPPending'))):
            p=positions(self.api,self.contract)[name]
            orders=self.pending()
            if (D(p['size']) and not orders and self.b.get('continuous') and self.b.get('run')
                    and self.b.get('watch') and not self.b.get('closing') and not self.w.cancel.is_set()
                    and not l.get('stopCheck') and isolated(p,self.leverage)
                    and D(p['size'])==D(l['n']) and D(p['entry_price'])==D(l['entry'])
                    and all((D(p['mark_price'])-D(level))*self.b['side']>0
                            for level in (l['sl'],l.get('localSL',l['sl'])))):
                a=l['take']
                order=self.api('/orders/'+a['id'])
                verify(order,self.contract,a['token'],-D(l['n']),a['price'],True)
                require(orderid(order)==a['id'],'익절 주문 번호 불일치')
                if (order['status']=='open' and not amount(order)) or (
                        order['status']=='finished' and amount(order)==abs(D(l['n']))):
                    l['stopCheck']=True
                    self.log('보호 주문 미조회 · 익절 체결·잔량 재확인 중 · 신규 진입 보류 · Gate 확인')
                    self.save()
                    return False
        if not D(p['size']):
            if l.get('rest'):
                self.cancel_rest();return False
            if l.get('take'):self.track_tp(l,cancel=True)
            if D(l.get('closedTP','0'))==abs(D(l['wantedFilled'])):self.b['cause']='익절 · 메이커'
            self.clear_flat(l,name,orders)
            return False
        if l.get('rest') and (D(p['size'])!=D(l['n']) or D(p['entry_price'])!=D(l['entry'])):
            self.cancel_rest();return False
        self.b.pop('closePending',None)
        require(D(p['entry_price'])==D(l['entry']) and D(p['size'])*D(l['n'])>0 and
                abs(D(p['size']))<=abs(D(l['n'])),'외부 수량 변경 · Gate 확인')
        if l['phase'] not in ('active','protecting') or not self.sync_stop(l,name,p,orders):
            self.b['run']=False
            reason=('격리 배율 불일치' if not isolated(p,self.leverage) else
                    '보호 주문 미조회' if not orders else '보호 주문 정보 또는 관리 상태 불일치')
            self.b['stopReason']=reason+' · 신규 진입 정지'
            raise RuntimeError(reason+' · 자동 종료 보류 · Gate 즉시 확인')
        if l.pop('stopCheck',None):self.log('보호 주문 재확인 완료 · 보유 관리 유지')
        if l['phase']=='protecting':
            require(l.get('pendingSL'),'손절 등록 상태 직접 확인 필요')
            self.keep_stop(l,name,p,l['pendingSL'])
        if l.get('localSL') and (D(p['mark_price'])-D(l['localSL']))*self.b['side']<=0:
            self.exit('손절');return False
        o=self.track_tp(l) if l.get('take') else None
        filled=D(l.get('closedTP','0'))
        if o and o['status']=='open':filled+=amount(o)
        if filled and l.get('rest'):
            self.cancel_rest();return False
        expected=abs(D(l['wantedFilled']))-filled
        if abs(D(p['size']))!=expected:
            p=positions(self.api,self.contract)[name]
            if not D(p['size']):return False
            require(abs(D(p['size']))==expected and D(p['size'])*D(l['n'])>0 and D(p['entry_price'])==D(l['entry']),'익절 체결 수량 대조 필요')
        pos=self.b['pos'];pos['mark']=float(p['mark_price']);pos['remain']=float(expected)*self.b['unit']
        if l.get('addAt'):
            d=1 if name=='long' else -1
            if (D(p['mark_price'])-D(l['addAt']))*d<=0:
                self.add_once(l,name,d,filled)
                return False
        if not is_crsi(self.b['c']) and not l.get('take'):
            l['n']=str(D(p['size']))
            if l.get('attempts',0)<3:self.post_tp(name)
            else:
                self.b['run']=False
                self.log('익절 주문 종료 3회 · 손절 유지, 신규 진입 중단 · Gate 확인')
        return True

    def wait_retouch(self,l,name,d,p,at,reason):
        # Only before submission or after a verified terminal zero fill.
        b=self.b
        if (D(p['mark_price'])-D(at))*d<=0:return False
        if (not b.get('run') or b.get('closing') or self.w.cancel.is_set()
                or (b.get('expiry') and time.time()>=b['expiry'])
                or self.w.data['guard'].get('block')):return False
        if (not isolated(p,self.leverage) or D(p['size'])!=D(l['n'])
                or D(p['entry_price'])!=D(l['entry']) or not self.has_stop(name,self.pending())):return False
        require(not l.get('adding') and not l.get('take'),'주문 상태 확인 필요')
        l.update(addAt=at,attempts=0)
        b['pos']['mark']=float(p['mark_price'])
        self.save()
        self.log('2차 진입 대기 · %s · 표시가 %s · 기준 %s · 비상 손절 유지',reason,p['mark_price'],at)
        if not is_crsi(b['c']):self.post_tp(name)
        return True

    def add_once(self,l,name,d,filled):
        b=self.b;w=self.w
        at=l['addAt']
        if w.peer_blocked():return
        if filled or not b.get('run') or b.get('closing') or w.cancel.is_set():
            self.exit('분할 중지 · 최초 손절');return
        if not self.current(l,name):return
        if D(l.get('closedTP','0')):
            self.exit('부분 익절 후 최초 손절');return
        q=D(l['second'])
        acc=self.api('/accounts')
        from rules import discretionary
        p=positions(self.api,self.contract)[name]
        if not D(p['size']):return
        mark=D(p['mark_price'])
        reason=None
        if not w.losscheck(float(check_account(acc))):reason='일일 손실 한도'
        elif not isolated(p,self.leverage):reason='격리 배율 변경'
        elif (mark-D(l['sl']))*d<=0:reason='비상 손절선 도달'
        else:reason=discretionary(b['c'],b['pos'],int(time.time()),float(mark))
        if reason:
            self.exit('분할 중지 · '+reason);return
        if (mark-D(at))*d>0:
            if not self.wait_retouch(l,name,d,p,at,'주문 전 가격 회복'):
                self.exit('분할 중지 · 운영 상태 또는 보호 주문 확인')
            return
        if q*D(str(b['unit']))*max(mark,D(at))/self.leverage>D(acc['available']):
            self.exit('분할 증거금 부족 · 최초 손절');return
        self.audit(positions(self.api,self.contract),self.pending())
        if not self.has_stop(name,self.pending()) or w.cancel.is_set() or (b.get('expiry') and time.time()>=b['expiry']):
            self.exit('분할 취소 · 최초 손절');return
        a=dict(contract=self.contract,size=format(q*d,'f'),price=at,tif='ioc',
               reduce_only=False,text='t-add'+uuid.uuid4().hex[:20])
        l.pop('addAt');l['adding']=a;self.save()
        if w.peer_blocked():
            l.pop('adding');l['addAt']=at;self.save();return
        if w.cancel.is_set():
            l.pop('adding');self.save();self.exit('분할 취소');return
        # Persist intent before POST. Never submit the same addition twice.
        try:o=self.api('/orders','POST',a.copy())
        except GateFailure as exc:
            if any(code in str(exc) for code in ('HTTP 400 ','HTTP 422 ')):
                l.pop('adding');self.save();self.exit('분할 거절 · 최초 손절')
            raise
        self.resolve_add(l,name,o)

    def resolve_add(self,l,name,o=None):
        a=l['adding'];d=1 if name=='long' else -1
        if o is None:o=self.api('/orders/'+a['text'])
        require(o.get('text')==a['text'] and o.get('contract')==self.contract and
                o.get('tif')=='ioc' and D(o['size'])==D(a['size']) and
                D(o['price'])==D(a['price']) and o.get('status')=='finished' and
                not o.get('is_reduce_only',o.get('reduce_only',False)) and
                0<=amount(o)<=abs(D(a['size'])),'분할 주문 미확정 · Gate 확인')
        q=amount(o);n=D(l['n'])+q*d
        p=positions(self.api,self.contract)[name]
        if not D(p['size']):
            l.pop('adding');self.save();return
        if q and D(p['size'])==q*d and not self.has_stop(name,self.pending()):
            self.b['cause']='손절과 추가 체결 겹침'
            self.b['run']=False;self.flatten(name);l.pop('adding');self.save()
            raise RuntimeError('손절과 추가 체결 겹침 · 잔량 종료, Gate 기록 확인')
        require(D(p['size'])==n,'분할 체결 수량 확인 필요')
        if not q:
            l.pop('adding')
            if self.wait_retouch(l,name,d,p,a['price'],'2차 미체결 후 가격 회복'):return
            self.save();self.exit('추가 미체결 · 최초 손절');return
        entry=D(p['entry_price']);require(entry>0,'평단 확인 필요')
        old=l['ids'][0];l.pop('adding')
        l.update(entry=str(entry),n=str(n),wantedFilled=str(n),attempts=0,added=str(q),addOrder=str(o.get('id','')))
        qty=float(abs(n))*self.b['unit']
        self.b['pos'].update(entry=float(entry),qty=qty,remain=qty,contracts=float(abs(n)),best=0.,mark=float(p['mark_price']))
        l['phase']='protecting';self.save()
        sl=self.refresh_stop(l,name,d,p,old,entry)
        self.log('분할 추가 %s계약 · 평단 %s · 손절 %s',q,entry,sl)
        self.post_tp(name)

    def keep_stop(self,l,name,p,sl):
        d=1 if name=='long' else -1
        require(D(p['size'])==D(l['n']) and D(p['entry_price'])==D(l['entry']) and
                isolated(p,self.leverage),'손절 대조 전 수량 확인 필요')
        if not l.get('manualSL') and (D(sl)-D(l['sl']))*d>0:
            l['localSL']=sl
            self.log('손절 변경 미반영 · Gate 기존 손절 %s 유지 · 봇 손절 %s 감시',l['sl'],sl)
        l.pop('pendingSL',None)
        l['phase']='active';self.save()

    def refresh_stop(self,l,name,d,p,old,entry):
        sl=rounded(entry*(1-d*self.stop),D(l['tick']),d>0)
        try:
            l['pendingSL']=sl;self.save()
            require(self.sync_stop(l,name,p,self.pending()),'비상 손절 확인 필요')
            if l.get('manualSL'):
                self.keep_stop(l,name,p,l['sl'])
                return l['sl']
            if (D(p['mark_price'])-D(sl))*d<=0:
                self.keep_stop(l,name,p,sl)
                raise RuntimeError('손절선 도달 · 보유분 재확인')
            if D(sl)!=D(l['sl']):
                require(l['ids']==[old] and old.isdigit() and int(old)>0,'보호 주문 번호 확인 필요')
                # Amend in place. Never cancel protection or create a second full-close stop.
                body=dict(order_id=int(old),size=0,price='0',trigger_price=sl,
                          price_type=1,auto_size='close_'+name)
                try:
                    self.api('/price_orders/amend/'+old,'PUT',body)
                except Exception as err:
                    detail=str(err)[:135] if isinstance(err,GateFailure) else type(err).__name__
                    self.log('손절 수정 응답 미확인 · %s · 재전송 없이 기존 주문 대조',detail)
                for attempt in range(3):
                    pending=self.pending()
                    x=pending.get(old,{})
                    if D(x.get('trigger',{}).get('price','0'))==D(sl):
                        require(self.has_stop(name,pending,expected_price=sl),'수정된 전량 보호 주문 확인 실패')
                        l['sl']=sl
                        self.log('분할 보호 손절 수정 확인 · 주문 %s · 표시가 %s',old,sl)
                        break
                    require(self.has_stop(name,pending),'기존 손절 확인 실패')
                    if attempt<2:time.sleep(.15)
                else:
                    latest=positions(self.api,self.contract)[name]
                    require(self.sync_stop(l,name,latest,self.pending()),'기존 손절 재확인 실패')
                    self.keep_stop(l,name,latest,sl)
                    require((D(latest['mark_price'])-D(sl))*d>0,'손절선 도달 · 재확인')
                    return l['sl']
            l.pop('pendingSL',None)
            l['phase']='active';self.save()
        except Exception as err:
            self.b['run']=False
            detail=str(err)[:135] if isinstance(err,RuntimeError) else type(err).__name__
            if self.b.get('pos'):self.b['pos']['stopError']=detail
            self.log('분할 손절 갱신 실패 · %s',detail)
            self.save();raise
        return sl
