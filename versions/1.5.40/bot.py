"""Gate USDT perpetual. Python 3.10+. Single dedicated classic account."""
import argparse, getpass, hashlib, hmac, json, logging, os, time, uuid
from datetime import datetime, timezone, timedelta
from decimal import Decimal as D, ROUND_UP, ROUND_DOWN
from pathlib import Path
from urllib import request, parse, error

import threading,socket
import http.client as web, io, ipaddress
ENTRY=threading.Lock()
C = 'BTC_USDT'
ETH='ETH_USDT'
POS = '/dual_comp/positions/' + C
HOUR = 3600
BAR = 180
MAX_HOLD = 1800
STOP = D('0.005')
STRATEGY='Dandan-Pro-1'
INTERVAL = '3m'
WINDOW = 60
KST = timezone(timedelta(hours=9))
log = logging.warning

def require(ok, msg):
    if not ok:
        raise RuntimeError(msg)

class NoRedirect(request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None

class GateFailure(RuntimeError):
    pass

def check_ipv4():
    # Deliberately separate from all authenticated clients.
    with request.build_opener(NoRedirect).open('https://api.ipify.org',timeout=5) as r:
        ip=ipaddress.IPv4Address(r.read(64).decode('ascii').strip())
        if not ip.is_global or ip.is_multicast:raise ValueError()
        return str(ip)

class ReadLink:
    def __init__(self):
        self.conn=None
        self.last=0
    def reset(self):
        if self.conn:self.conn.close()
        self.conn=None
    def read(self,host,target,headers):
        if time.monotonic()-self.last>12:self.reset()
        if self.conn is None:self.conn=web.HTTPSConnection(host,timeout=6)
        try:
            self.conn.request('GET',target,headers=headers)
            r=self.conn.getresponse()
            data=r.read()
            if r.status!=200:
                raise error.HTTPError(target,r.status,r.reason,r.headers,io.BytesIO(data))
            self.last=time.monotonic()
            return data
        except Exception:
            self.reset()
            raise

class Gate:
    def __init__(self, mode, key='', secret=''):
        self.host = 'https://api-testnet.gateapi.io' if mode=='testnet' else 'https://api.gateio.ws'
        self.key, self.secret = key, secret
        self.http = request.build_opener(NoRedirect)
        self.local=threading.local()
        self.direct=not request.getproxies().get('https')

    def __call__(self, endpoint, method='GET', body=None, public=False, **params):
        if endpoint=='/orders' and method=='POST':
            price=D(str(body['price']))
            require(price.is_finite() and (price>0 or (price==0 and body.get('reduce_only') is True and
                    body.get('auto_size') in ('close_long','close_short') and body.get('size')==0)),
                    '시장가 진입 차단')
        path = '/api/v4/futures/usdt' + endpoint
        query = parse.urlencode(params)
        raw = json.dumps(body,separators=(',',':')).encode() if body else b''
        headers = {'X-Gate-Size-Decimal':'1','Content-Type':'application/json','Accept':'application/json'}
        if not public:
            stamp = str(int(time.time()))
            msg = '\n'.join([method,path,query,hashlib.sha512(raw).hexdigest(),stamp])
            sign = hmac.new(self.secret.encode(),msg.encode(),'sha512').hexdigest()
            headers.update(KEY=self.key,Timestamp=stamp,SIGN=sign)
        url = self.host + path + ('?' + query if query else '')
        req = request.Request(url,raw or None,headers,method=method)
        try:
            if self.direct and not public and method=='GET' and body is None:
                if not hasattr(self.local,'link'):self.local.link=ReadLink()
                try:
                    data=self.local.link.read(parse.urlsplit(self.host).hostname,req.selector,headers)
                    return json.loads(data,parse_float=D) if data else {}
                except (OSError,web.HTTPException) as exc:
                    if isinstance(exc,error.HTTPError):raise
                    # Closed keep-alive connection. Only repeat an idempotent read.
            with self.http.open(req,timeout=6) as r:
                data = r.read()
                return json.loads(data,parse_float=D) if data else {}
        except error.HTTPError as e:
            try:
                label = json.loads(e.read()).get('label','')
            except Exception:
                label = ''
            import re
            label=label if isinstance(label,str) and re.fullmatch('[A-Z_0-9]{1,60}',label) else 'UNKNOWN'
            rid=(e.headers or {}).get('X-Gate-Trace-ID') or (e.headers or {}).get('X-Request-ID','')
            rid=rid if re.fullmatch('[A-Za-z0-9:._-]{1,96}',rid) else ''
            exc=GateFailure(f'Gate {method} {endpoint} HTTP {e.code} {label}')
            exc.ref=rid
            exc.retry_read=method=='GET' and e.code in (408,500,502,503,504)
            raise exc from None
        except (TimeoutError,ConnectionError,socket.gaierror,error.URLError,web.IncompleteRead) as e:
            if method=='GET' and isinstance(getattr(e,'reason',e),(TimeoutError,ConnectionError,socket.gaierror,web.IncompleteRead)):
                e.retry_read=True
            raise

def qty(meta, capital, available, price, dist,leverage=5):
    # Capital is the requested initial margin per entry.
    mult=D(meta['quanto_multiplier'])
    require(capital>0 and price>0 and mult>0 and leverage>0,'주문 크기 입력 오류')
    require(capital<=available,'사용 가능 증거금 부족')
    coins=capital*D(leverage)/price
    minimum=D(str(meta['order_size_min']))
    step=minimum if meta.get('enable_decimal') is True and 0<minimum<1 else D(1)
    count=(coins/mult/step).to_integral_value(rounding=ROUND_DOWN)*step
    require(count<=D(str(meta['order_size_max'])),'거래소 최대 주문 수량 초과')
    return count if count>=minimum else D(0)

def limits(m,contract,lev):
    require(m.get('name')==contract and not m.get('in_delisting') and m.get('status','trading')=='trading','계약명 또는 거래 상태 확인 필요')
    require(D(m['leverage_min'])<=lev<=D(m['leverage_max']),'거래소 허용 배율 범위를 벗어났습니다.')

def rounded(price,tick,up):
    return format((price/tick).to_integral_value(rounding=ROUND_UP if up else ROUND_DOWN)*tick,'f')

SIDES=('long','short')

def check_account(a):
    mode=a.get('position_mode')
    require(mode=='dual' or (not mode and a.get('in_dual_mode') is True),
            'Gate 일반 양방향(Hedge Mode) 전용입니다. 단방향·분할 모드는 지원하지 않습니다.')
    require(str(a.get('margin_mode','0'))=='0','통합 증거금 모드는 지원하지 않습니다.')
    require(D(a.get('total') or '0')>0,'선물 total이 0 이하입니다. 계좌 유형과 선물 잔고를 확인하세요.')
    return D(a['total'])

def positions(api,contract=C):
    rows=api('/dual_comp/positions/'+contract)
    require(isinstance(rows,list) and len(rows)==2,'양방향 포지션 두 건을 확인하지 못했습니다.')
    result={}
    for p in rows:
        require(p['contract']==contract and p['mode'] in ('dual_long','dual_short'),'양방향 응답 오류')
        name=p['mode'][5:]
        require(D(p['size'])*(1 if name=='long' else -1)>=0,'계약 방향 오류')
        result[name]=p
    require(set(result)==set(SIDES),'포지션 방향 누락')
    return result

def isolated(p,lev=5):
    return D(p['leverage'])==lev and p.get('pos_margin_mode','isolated')=='isolated'

def closing(name,contract=C):
    require(name in SIDES,'잘못된 종료 방향')
    return dict(contract=contract,size=0,price='0',auto_size='close_'+name,reduce_only=True,tif='ioc')

def trigger(side,price,stop,contract=C):
    name='long' if side>0 else 'short'
    return dict(initial=closing(name,contract),
                trigger=dict(strategy_type=0,price_type=1,price=price,
                             rule=2 if (side>0)==stop else 1,expiration=86400),
                order_type='close-'+name+'-position',pos_margin_mode='isolated')

class Bot:
    def pending(self):
        rows=self.api('/price_orders',status='open',contract=self.contract,limit=100)
        require(all(x.get('initial',{}).get('contract')==self.contract for x in rows),'다른 종목의 조건 주문 응답')
        return {str(int(x['id'])):x for x in rows}

    def owned(self):
        return {i for k in SIDES for i in self.s[k].get('ids',[])}

    def flatten(self,name):
        self.log('%s 전량 종료 시도. 반대 방향은 유지합니다.',name)
        cause=self.b.get('cause','긴급 종료')
        require(cause not in ('익절','CRSI 익절','익절 · 메이커'),'익절 시장가 차단')
        require('익절' not in cause or cause=='부분 익절 후 최초 손절','익절 시장가 차단')
        order=closing(name,self.contract)
        market=cause in ('손절','추적 손절','분할 중지 · 추적 손절','분할 중지 · 비상 손절선 도달')
        if not market:
            # Bounded aggressive limit. Never retry a rejected or partial IOC as market.
            ob=self.api('/order_book',public=True,contract=self.contract,limit=5)
            bid,ask=D(ob['bids'][0]['p']),D(ob['asks'][0]['p'])
            require(0<bid<ask and ask.is_finite(),'종료 호가 확인 필요')
            order['price']=format(bid if name=='long' else ask,'f')
        kind='시장가 요청' if market else '지정가 IOC 요청'
        self.log('%s · %s · %s',kind,name,cause)
        reply=self.api('/orders','POST',order)
        oid=str((reply or {}).get('id') or '미확인')
        if self.b.get('pos'):
            self.b['pos'].update(exitType=kind,exitOrder=oid)
        self.log('%s 응답 · %s · 주문 %s',kind,cause,oid)
        time.sleep(1)
        require(D(positions(self.api,self.contract)[name]['size'])==0,name+' 미청산 잔량! Gate 직접 확인')
        self.log('%s 종료 확인',name)

    def protected(self,name,orders):
        ids=self.s[name]['ids']
        return len(set(ids))==2 and all(i in orders and
            orders[i].get('order_type')=='close-'+name+'-position' and
            orders[i].get('initial',{}).get('auto_size','close_'+name)=='close_'+name
            for i in ids)

def validate(x):
    if not x or not x.isascii() or not x.isprintable() or any(i.isspace() for i in x):
        raise ValueError('빈 입력 또는 공백·특수 제어 문자 감지. Gate 복사 버튼으로 다시 복사하세요.')
    if x.lower().endswith('_auto') or '*' in x or x.startswith(('...', '…')):
        raise ValueError('관리용 이름 또는 가려진 값입니다. 원본 전체를 사용하세요.')
    if len(x)>=16 and x[:len(x)//2]==x[len(x)//2:]:
        raise ValueError('같은 값이 두 번 붙여넣어진 것으로 보입니다.')

