"""Read-only, account-local CRSI fee estimates for Gate USDT perpetuals."""
from decimal import Decimal as D
import threading,time

def number(x):
    v=D(str(x))
    if not v.is_finite():raise ValueError()
    return v

def identity(k,l):
    return (k,str(l.get('order','')),str(l.get('addOrder','')),str(l.get('wantedFilled','0')),
            str(l.get('added','0')),str(l.get('token','')))

def fills(api,k,oid,expected,unit,maker=None):
    if not oid.isdigit() or int(oid)<=0 or not expected:raise ValueError()
    rows=api('/my_trades',contract=k,order=oid,limit=100)
    if not isinstance(rows,list) or not rows:raise ValueError()
    total=cost=D(0);seen=set()
    for x in rows:
        i=str(x['id']);q=number(x['size']);fee=number(x['fee']);price=number(x['price'])
        if (x['contract']!=k or str(x['order_id'])!=oid or not i.isdigit() or i in seen
            or q*expected<=0 or price<=0 or number(x.get('close_size',0))!=0
            or number(x.get('point_fee',0)) or number(x.get('gt_fee',0))
            or x.get('fee_currency','USDT')!='USDT' or x.get('role') not in ('maker','taker')
            or abs(fee)>abs(q)*unit*price*D('.01')):raise ValueError()
        if fee<0 and not (x['role']=='maker' and maker is not None and maker<0):raise ValueError()
        seen.add(i);total+=q;cost+=fee
    if total!=expected:raise ValueError()
    return cost

def load(api,key,unit,old=None):
    k,first,second,n,extra,_=key
    n=number(n);extra=number(extra);unit=number(unit)
    if unit<=0 or not 0<=extra<abs(n):raise ValueError()
    signed=extra if n>0 else -extra
    out={}
    try:
        r=api('/fee',contract=k)[k]
        tk=number(r['taker_fee']);mk=number(r['maker_fee'])
        if 0<=tk<=D('.01') and -D('.01')<=mk<=D('.01'):out.update(taker=tk,maker=mk)
    except Exception:pass
    for field,oid,count in [('first',first,n-signed),('second',second,signed)]:
        if not count:continue
        if old and field in old:out[field]=old[field];continue
        try:out[field]=fills(api,k,oid,count,unit,out.get('maker'))
        except Exception:pass
    return out

class Cache:
    def __init__(self):
        self.items={};self.pending=set();self.lock=threading.Lock()
    def quote(self,api,k,b):
        key=identity(k,b['leg']);unit=b['unit'];now=time.monotonic()
        with self.lock:
            ts,old=self.items.get(key,(-1e10,{}));age=now-ts
            complete='taker' in old and 'first' in old and (not number(key[4]) or 'second' in old)
            start=age>=(60 if complete else 20) and key not in self.pending
            if start:self.pending.add(key)
        if start:
            def fetch():
                try:result=load(api,key,unit,old)
                except Exception:result={}
                with self.lock:
                    self.items[key]=(time.monotonic(),result)
                    self.pending.discard(key)
                    if len(self.items)>128:self.items.pop(next(iter(self.items)))
            threading.Thread(target=fetch,daemon=True).start()
        return old if age<=90 else {k:v for k,v in old.items() if k in ('first','second')}

def estimate(b,price,r):
    p=b['pos'];c=b['c'];leg=b['leg'];qty=number(p['qty']);entry=number(p['entry'])
    mark=number(price);fallback=number(c.get('crFee',.075))/100
    tk=r.get('taker',fallback);mk=r.get('maker',fallback)
    extra=number(leg.get('added',0))*number(b['unit'])
    first_value=(qty-extra)*number(leg.get('firstPrice',leg.get('limit',entry))) if extra else qty*entry
    second_value=max(D(0),entry*qty-first_value)
    actual='first' in r and (not extra or 'second' in r)
    # Never budget a rebate before it is confirmed. GTC can take liquidity.
    cost=r.get('first',first_value*(tk if leg.get("entryTif")=="fok" else max(D(0),mk)))
    if extra:cost+=r.get('second',second_value*max(mk,tk))
    closing=mark*qty*tk
    slip=mark*qty*number(c.get('crSlip',.025))/100
    net=(mark-entry)*p['d']*qty-cost-closing-slip
    source='체결 내역' if actual else '일부 추정' if 'first' in r or 'second' in r else '요율 추정' if 'maker' in r else '설정값'
    via='Gate' if 'taker' in r else '설정값'
    label=f'진입 {cost:.5f} USDT ({source}) · 청산 {closing:.5f} USDT ({via} {tk*100:.4f}%) · 오차 여유 {slip:.5f}'
    return net,label
