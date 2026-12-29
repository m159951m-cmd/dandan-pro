import patrick
import math,statistics,time,json
from collections import defaultdict
from pathlib import Path
from datetime import datetime, timezone, timedelta
KST=timezone(timedelta(hours=9))
def stamp(t,fmt='%Y-%m-%d %H:%M:%S'):return datetime.fromtimestamp(t,KST).strftime(fmt)
def day(t):return stamp(t,'%Y-%m-%d')
def now():return int(time.time())
def fr(x):return float(x)
def check(ok,msg):
    if not ok:raise RuntimeError(msg)
intervals={'1m':60,'3m':180,'5m':300,'15m':900,'30m':1800,'1h':3600}
names=['자유 설정','RSI 반등','볼린저 회귀','거래량 돌파','EMA 눌림목','VWAP 회귀','패트릭 박스권','패트릭 돌파 리테스트','패트릭 가짜 돌파 반전','RSI 완화 반전','RSI 추세 돌파','RSI 눌림목','RSI 다중 신호','CRSI 실시간 70/30']
ops=['이하','이상','상향 돌파','하향 돌파']
metrics=['RSI','밴드 위치 %','거래량 %','단기 EMA 이격 %','중기 EMA 이격 %','장기 EMA 이격 %','EMA 단기−중기','EMA 중기−장기','SMA 단기−중기','MACD 히스토그램','VWAP 이격 %','스토캐스틱 %K','ATR %','가격 변화 %','직전 고점 돌파 %','직전 저점 이탈 %','밴드 하단 접촉','밴드 상단 접촉','RSI 직전 8봉 최고','RSI 직전 8봉 최저']
PATRICK_KINDS=(6,7,8)
RSI_KINDS=(9,10,11,12)
RSI_METRICS=(0,18,19)
def is_patrick(c):return c.get('kind',0) in PATRICK_KINDS
def is_rsi(c):return c.get('kind',0) in RSI_KINDS
def is_crsi(c):return c.get('kind')==13

def crsi_series(prices):
    # Wilder RSI(3), RSI(2) of the signed closing streak, and
    # percentage of the prior 100 one-bar returns <= current return.
    gain=loss=up=down=0.
    streak=0
    returns=[]
    for i in range(1,len(prices)):
        x,old=prices[i],prices[i-1]
        check(0<x<math.inf and 0<old<math.inf,'CRSI 가격 확인 필요')
        d=x-old
        nxt=max(0,streak)+1 if d>0 else min(0,streak)-1 if d<0 else 0
        delta=nxt-streak
        streak=nxt
        gain+=(max(d,0)-gain)/min(i,3)
        loss+=(max(-d,0)-loss)/min(i,3)
        up+=(max(delta,0)-up)/min(i,2)
        down+=(max(-delta,0)-down)/min(i,2)
        roc=d/old
        if len(returns)==100:
            rank=sum(v<=roc for v in returns)
            price_rsi=100*gain/(gain+loss) if gain+loss else 50.
            streak_rsi=100*up/(up+down) if up+down else 50.
            score=(price_rsi+streak_rsi+rank)/3
            if gain+loss==0:score=50.
            yield i,score
            returns.pop(0)
        returns.append(roc)

def crsi_signal(c,r,px):
    d=1 if r<=c['crLow'] and c['direction']!=2 else -1 if r>=c['crHigh'] and c['direction']!=1 else 0
    return (d,r,px,px,'CRSI 조건 대기' if not d else f'CRSI {r:.2f}',[r])

def crsi_estimated_net(p,price,fee=.00075,slip=.00025):
    """Estimated close PnL after both-side fees and adverse close slippage."""
    qty=p['qty'];entry=p['entry'];d=p['d']
    return (price-entry)*qty*d-fee*qty*(entry+price)-slip*qty*price

def crsi_exit(c,p,score,price,fee=.00075,slip=.00025,*,net=None):
    reached=(p['d']>0 and score>=c.get('crExitLong',70)) or (p['d']<0 and score<=c.get('crExitShort',30))
    if net is None:net=crsi_estimated_net(p,price,fee,slip)
    return 'CRSI 익절' if reached and net>=0 else None

def template(i=0):
    c=dict(name=names[i],coin='BTC',tf='5m' if not i else '3m' if i==4 else '1m',wait=3,splitEntry=False,cap=50.,lev=5,mode=0,direction=0,compound=False,kind=i,
      rsi=14 if not i else 7,bb=20,sd=2.,vol=20,fast=9,mid=21,slow=60,macf=12,macs=26,macsig=9,vwap=60,stoch=14,atr=14,change=5,
      anyL=False,anyS=False,L=[[0,0,30]],S=[[0,1,70]],tp=.7,sl=.4,roi=False,trail=0.,exitL=0.,exitS=0.,hold=15,cool=3,onStart=False,edge=True,limit=0,lossN=3,rest=15,duration=0,until=0,finish=False,center=False)
    if i==1:c.update(L=[[0,2,25]],S=[[0,3,75]],tp=.5,sl=.35,hold=10)
    if i==2:c.update(L=[[1,2,0],[0,0,40]],S=[[1,3,100],[0,1,60]],center=True)
    if i==3:c.update(L=[[2,1,300],[14,1,.001]],S=[[2,1,300],[15,0,-.001]],tp=.8,trail=.4)
    if i==4:c.update(L=[[6,1,0],[7,1,0],[3,2,0]],S=[[6,0,0],[7,0,0],[3,3,0]],tp=1.)
    if i==5:c.update(L=[[10,2,-.5],[0,0,40]],S=[[10,3,.5],[0,1,60]],tp=.6)
    if i in PATRICK_KINDS:c.update(tf='15m',hold=720,sl=2.,overlap=False,boxBars=48,pole=.6,zone=15.,wide=.8,delta=True,L=[],S=[],edge=False)
    if i in RSI_KINDS:
        # Crossing signals are one closed candle wide: disabling edge avoids
        # inadvertently skipping a new crossing on the next completed candle.
        c.update(tf='3m',rsi=9,tp=.6,sl=.35,hold=15,cool=1,edge=False)
        if i==9:c.update(L=[[0,2,35]],S=[[0,3,65]])
        if i==10:c.update(L=[[0,2,55]],S=[[0,3,45]])
        if i==11:c.update(L=[[0,2,50],[18,1,55]],S=[[0,3,50],[19,0,45]])
        if i==12:c.update(L=[[0,2,35],[0,2,50],[0,2,55]],S=[[0,3,65],[0,3,50],[0,3,45]],anyL=True,anyS=True)
    if i==13:c.update(tf='3m',crLow=30.,crHigh=70.,crExitLong=70.,crExitShort=30.,crFee=.075,crSlip=.025,L=[],S=[],edge=False,tp=.6,sl=.35,cool=1)
    return c
def value(c,k):return c[k]/100/(c['lev'] if c['roi'] else 1)
def compare(rule,a,b):
    m,o,v=rule
    return (b[m]<=v,b[m]>=v,a[m]<v<=b[m],a[m]>v>=b[m])[o]
def match(c,key,a,b):
    return bool(c[key]) and (any if c['any'+key] else all)(compare(x,a,b) for x in c[key])
def candle(x):
    return (int(x['t']),*[float(x[k]) for k in ('o','h','l','c','v')])
def features(c,rows):
    if is_crsi(c):
        for idx,r in crsi_series([row[4] for row in rows]):
            yield idx,crsi_signal(c,r,rows[idx][4])
        return
    # Each emitted signal is derived exclusively from a completed candle.
    p=[z[4] for z in rows];h=[z[2] for z in rows];l=[z[3] for z in rows];vol=[z[5] for z in rows]
    ema={};gain=loss=at=sig=0.;prev=None;prior={};rsi_prev=[];needed={r[0] for r in c['L']+c['S']}
    n=c['rsi'];b=c['bb'];v=c['vol'];w=c['vwap'];s=c['stoch'];f=c['fast'];m=c['mid'];a=c['atr']
    warm=max(3,f,m,c['slow'],n,b,v,w,s,a,c['change'],c['macs']+c['macsig'])
    for i,x in enumerate(p):
        for k in set((f,m,c['slow'],c['macf'],c['macs'])):
            z=ema.get(k,x);ema[k]=z+(x-z)*2/(k+1)
        mac=ema[c['macf']]-ema[c['macs']];sig+=(mac-sig)*2/(c['macsig']+1)
        if not i:continue
        d=x-p[i-1];q=min(n,i)
        gain+=(max(0,d)-gain)/q;loss+=(max(0,-d)-loss)/q
        at+=(max(h[i],p[i-1])-min(l[i],p[i-1])-at)/min(a,i)
        r=100*gain/(gain+loss) if gain+loss else 50.
        # Only earlier completed candles; the current RSI is not in the window.
        highest=max(rsi_prev,default=r);lowest=min(rsi_prev,default=r)
        rsi_prev.append(r);rsi_prev=rsi_prev[-8:]
        if i<warm:continue
        band=p[i-b+1:i+1];mean=sum(band)/b;dev=math.sqrt(sum((u-mean)**2 for u in band)/b)*c['sd']
        av=sum(vol[i-v:i])/v
        vw=x
        if 10 in needed:
            total=sum(vol[i-w+1:i+1])
            if total:vw=sum((h[j]+l[j]+p[j])*vol[j] for j in range(i-w+1,i+1))/3/total
        lo=min(l[i-s+1:i+1]);hi=max(h[i-s+1:i+1])
        y=[r,50+50*(x-mean)/dev if dev else 50,100*vol[i]/av if av else 0,*[(x/ema[k]-1)*100 for k in (f,m,c['slow'])],ema[f]-ema[m],ema[m]-ema[c['slow']],sum(p[i-f+1:i+1])/f-sum(p[i-m+1:i+1])/m,mac-sig,(x/vw-1)*100,100*(x-lo)/(hi-lo) if hi>lo else 50,at/x*100,(x/p[i-c['change']]-1)*100,(x/max(h[i-v:i])-1)*100,(x/min(l[i-v:i])-1)*100,int(l[i]<=mean-dev),int(h[i]>=mean+dev),highest,lowest]
        if prev is not None:
            if is_patrick(c):
                side,msg,levels=patrick.setup(c,rows,i)
                yield i,(side,r,mean,x,msg,y,levels)
                prev=y
                continue
            raw={k:match(c,k,prev,y) for k in 'LS'}
            ok=[k for k in 'LS' if raw[k] and (not c['edge'] or not prior.get(k)) and c['direction']!=('LS'.index(k)^1)+1]
            side=(1 if ok[0]=='L' else -1) if len(ok)==1 and prior else 0
            yield i,(side,r,mean,x,'양쪽 신호 충돌' if len(ok)>1 else '조건 유지 중' if any(raw.values()) and not side else '조건 대기',y)
            prior=raw
        prev=y
def reason(c,z):
    if is_patrick(c) or is_crsi(c):return z[4]

    return ' · '.join(f'{metrics[j]} {z[5][j]:.5g} ({v:g} {ops[o]})' for j,o,v in c['L' if z[0]==1 else 'S'])
def discretionary(c,p,t,price,z=None):
    d=p['d'];e=p['entry']
    p['best']=max(p['best'],d*(price/e-1))
    if c['trail'] and p['best']>=value(c,'trail') and d*(price/e-1)<=p['best']-value(c,'trail'):return '추적 손절'
    if t>=p['start']+c['hold']*60:return '시간 종료'
    if z:
        if c['center'] and d*(z[3]-z[2])>=0:return '중앙선'
        if d>0 and c['exitL'] and z[1]>=c['exitL'] or d<0 and c['exitS'] and z[1]<=c['exitS']:return 'RSI 종료'
def newpos(c,z,t,entry,qty):
    return dict(**({'boxLevels':patrick.levels(c,z,entry)} if is_patrick(c) else {}),d=z[0],start=t,entry=entry,qty=qty,why=reason(c,z),best=0.,mark=entry)
def size(c,net):
    budget=c['cap']+(net if c['compound'] else 0.)
    return max(0,budget)*c['lev']
def settle(p,t,out,why,fee=.00075,maker=None,market_tp=False):
    passive=why in ('익절','CRSI 익절') and not market_tp
    if maker is None:fees=p['qty']*(p['entry']+out)*fee
    else:fees=p['qty']*(p['entry']*maker+out*(maker if passive else fee))
    if maker is not None:fees+=p.get('addCost',0)*(fee-maker)
    return dict(**p,maker=(100 if passive else 50) if maker is not None else 0,end=t,out=out,exit=why,fees=fees,fund=0.,net=(out-p['entry'])*p['qty']*p['d']-fees)
def throttle(c,st,t,net):
    st['loss']=st.get('loss',0)+1 if net<0 else 0
    rest=c['cool']
    if c['lossN'] and st['loss']>=c['lossN']:
        rest=max(rest,c['rest']);st['loss']=0
    st['cool']=t+60*rest
def period(c,t):
    n=c['duration']
    if n==-1:return (t+32400)//86400*86400+54000
    if n==-2:return c['until']
    return t+n*60 if n else 0
def simulate(c,rows,start,fee=.00075,slip=.00025,daily=1,maker=None):
    tf=intervals[c['tf']];pos=None;tr=[];st={};net=0;date='';last=rows[-1][0]
    for i,z in features(c,rows):
        if i+1>=len(rows):break
        t,op,high,low,cl,_=rows[i+1]
        if t<start:continue
        if date!=day(t):date=day(t);base=net;count=0
        def close(price,ts,msg):
            nonlocal net,pos
            market=c.get('marketTP',False)
            passive=maker is not None and msg in ('익절','CRSI 익절') and not market
            r=settle(pos,ts,price if passive else price*(1-pos['d']*slip),msg,fee,maker,market)
            net+=r['net'];throttle(c,st,ts,r['net']);tr.append(r);pos=None
        if pos:
            msg=discretionary(c,pos,t,op,z)
            if is_crsi(c) and not msg:msg=crsi_exit(c,pos,z[1],op,fee,slip)
            if msg:close(op,t,msg)
        if not pos and z[0] and t>=st.get('cool',0) and (not c['limit'] or count<c['limit']) and net-base>-c['cap']*daily/100 and size(c,net)>0:
            e=op if maker is not None else op*(1+z[0]*slip)
            if is_patrick(c) and not patrick.levels(c,z,e):continue
            pos=newpos(c,z,t,e,size(c,net)/e);count+=1
            if c.get('splitEntry'):pos['qty']*=.5;pos['split']=True
        if pos:
            d=pos['d'];e=pos['entry'];sl=e*(1-d*value(c,'sl'));tp=e*(1+d*value(c,'tp'))
            if pos.get('boxLevels'):sl,tp=pos['boxLevels']
            if pos.get('split') and (low<=sl if d==1 else high>=sl):
                if (op-e)*d<=-1.5*e*value(c,'sl') or net-base<=-c['cap']*daily/100:
                    close(min(op,sl) if d>0 else max(op,sl),t+tf,'손절')
                    continue
                fill=min(op,sl) if d>0 else max(op,sl)
                oldq=pos['qty'];added=oldq*e/sl;pos['addCost']=added*fill;pos['qty']=oldq+added;pos['best']=0.
                pos['entry']=(oldq*e+added*fill)/pos['qty'];pos['split']=False
                e=pos['entry'];sl=e*(1-d*value(c,'sl'));tp=e*(1+d*value(c,'tp'))
                # OHLC cannot establish intrabar order. Assume adverse exit first.
            if low<=sl if d==1 else high>=sl:close(min(op,sl) if d>0 else max(op,sl),t+tf,'손절')
            elif not is_crsi(c) and (high>=tp if d==1 else low<=tp):close(tp,t+tf,'익절')
            elif t==last:close(cl,t+tf,'기간 종료')
    return tr
def history(api,c,days,progress):
    step=intervals[c['tf']]
    if not days:
        check(c['coin'] in ('BTC','ETH'),'내장 시세는 BTC·ETH 전용입니다. 다른 종목은 최근 기간을 선택하세요.')
        folder=Path(__file__).parent/'sample'
        if step==180:
            rows=sorted(candle(x) for i in range(3) for x in json.loads((folder/(c['coin']+str(i)+'.json')).read_text()))
            warm=250
        else:
            rows=sorted(candle(x) for x in json.loads((folder/(c['coin']+'_'+c['tf']+'.json')).read_text()))
            warm=500
        check(all(b[0]-a[0]==step for a,b in zip(rows,rows[1:])),'내장 시세 누락')
        return rows,rows[warm][0]
    check(days*86400//step+500<=9970,'해당 봉의 조회 가능 기간을 초과했습니다.')
    end=now()//step*step;start=end-days*86400;cur=start-500*step;rows=[]
    while cur<end:
        until=min(end,cur+1800*step);progress('시세 수집  '+day(cur))
        page=api('/candlesticks',public=True,contract=c['coin']+'_USDT',interval=c['tf'],**{'from':cur,'to':until-1})
        data=sorted(candle(x) for x in page if cur<=int(x['t'])<until)
        check([x[0] for x in data]==list(range(cur,until,step)),'시세가 누락되었습니다. 더 짧은 기간을 선택하세요.')
        rows.extend(data);cur=until;time.sleep(.14)
    return rows,start
def summary(rows,cap):
    n=len(rows);wins=[x['net'] for x in rows if x['net']>0];loss=[x['net'] for x in rows if x['net']<0]
    eq=peak=cap;dd=win=lose=best=worst=0
    for x in rows:
        eq+=x['net'];peak=max(eq,peak);dd=min(dd,eq/peak-1)
        win=win+1 if x['net']>0 else 0;lose=lose+1 if x['net']<0 else 0;best=max(best,win);worst=max(worst,lose)
    net=eq-cap
    return [net,net/cap*100,n,100*len(wins)/n if n else None,dd*100,sum(wins)/-sum(loss) if loss else None,net/n if n else None,sum(x['fees'] for x in rows),sum(x['fund'] for x in rows),len(wins),len(loss),best,worst,sum(wins)/max(1,len(wins)),sum(loss)/max(1,len(loss)),sum(x['end']-x['start'] for x in rows)/60/max(1,n)]
