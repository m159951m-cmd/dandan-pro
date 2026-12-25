"""Read-only USDT position-close history. No bot balance or order state here."""
import math,re,json
from collections import Counter,defaultdict
from decimal import Decimal

def number(v):
    n=float(v)
    if not math.isfinite(n):raise ValueError('invalid amount')
    return n

def fingerprint(x):
    def norm(k):return str(Decimal(str(x.get(k) or 0)).normalize())
    return '|'.join([x['contract'],x['side']]+[norm(k) for k in ('time','first_open_time','long_price','short_price','pnl','max_size')])

def parse(x):
    if not re.fullmatch('[A-Z0-9]{1,24}_USDT',x['contract']) or x['side'] not in ('long','short'):raise ValueError()
    long=x['side']=='long';end=int(number(x['time']));opened=int(number(x.get('first_open_time') or 0))
    if not 0<=opened<=end<32503680000:raise ValueError()
    return dict(coin=x['contract'][:-5],d=1 if long else -1,end=end,start=opened or end,
        net=number(x['pnl']),fees=abs(number(x.get('pnl_fee') or 0)),fund=number(x.get('pnl_fund') or 0),
        entry=number(x.get('long_price' if long else 'short_price') or 0),
        out=number(x.get('short_price' if long else 'long_price') or 0),
        contracts=abs(number(x.get('max_size') or 0)),source='수동·기타',bot='수동·기타',exit='Gate 종료',why='단단 기록 외',qty=None,lev=None,closekey=fingerprint(x),unknown=not opened)

def fetch(api,since,until):
    # Closed intervals, <= 7 days. Re-query with overlap on subsequent syncs.
    result={};skipped=0
    while since<=until:
        hi=min(until,since+6*86400)
        offset=0;seen=set();occ=Counter()
        while True:
            page=api('/position_close',limit=100,offset=offset,**{'from':since,'to':hi})
            if not isinstance(page,list):raise ValueError()
            if not page:break
            signature=json.dumps(page,sort_keys=True,default=str)
            if signature in seen:raise ValueError('pagination repeated')
            seen.add(signature)
            for x in page:
                try:r=parse(x)
                except (KeyError,ArithmeticError,TypeError,ValueError):skipped+=1;continue
                if not since<=r['end']<=hi:continue
                key=r['closekey'];occ[key]+=1
                result[key+'#'+str(occ[key])]=r
            offset+=len(page)
            if len(page)<100:break
            if offset>=10000:raise ValueError('history too large')
        since=hi+1
    return result,skipped

def extras(data):
    # A position may appear at Gate before local reconciliation finishes.
    known=Counter();legacy=defaultdict(list);running=defaultdict(list)
    for b in data['bots'].values():
        coin=b['c']['coin']
        for r in b['hist']:
            if r.get('closekey'):known[r['closekey']]+=1
            else:legacy[coin,r['d'],int(r['end'])].append(r)
        leg=b.get('leg') or {};p=b.get('pos') or {}
        if leg or p:running[coin,p.get('d',b.get('side'))].append((leg.get('opened',p.get('start',0)),leg.get('entry',p.get('entry'))))
    rows=[]
    for r in data.get('closed',{}).values():
        k=r['closekey']
        if known[k]:known[k]-=1;continue
        idx=r['coin'],r['d'],r['end']
        pool=legacy.get(idx,[])
        match=next((x for x in pool if math.isclose(x['net'],r['net'],abs_tol=1e-8) and (not r['out'] or math.isclose(x['out'],r['out'],rel_tol=1e-7))),None)
        if match is not None:pool.remove(match);continue
        if any(r['end']>=opened-15 and (r['unknown'] or abs(r['start']-opened)<=15) and (not price or not r['entry'] or math.isclose(r['entry'],float(price),rel_tol=1e-7)) for opened,price in running[idx[:2]]):continue
        rows.append(r)
    return sorted(rows,key=lambda r:r['end'])

def rate(rows):
    return f"{sum(r['net']>0 for r in rows)*100/len(rows):.1f}%" if rows else '—'
