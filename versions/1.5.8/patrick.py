"""Closed-bar P/b strategy interpretations. All levels fixed before routing."""
def setup(c,rows,i):
    for n in range(c['boxBars'],11,-4):
        signal=window(c,rows,i,n)
        if signal[0]:return signal
    return signal

def window(c,rows,i,n):
    kind=c['kind']
    if i<n+12:return 0,'박스 준비',None
    # Reserve two bars for touch and confirmation, three for breakout.
    j=i-(2 if kind==7 else 1)
    box=rows[j-n:j];a,b=rows[i-1:i+1];x=b[4]
    top=max(r[2] for r in box);low=min(r[3] for r in box);w=top-low
    pole=box[0][1]-rows[j-n-8][1]
    if w<=0 or abs(pole)<w*c['pole']:return 0,'급등락 후 횡보 대기',None
    label=('P' if pole>0 else 'b')+f' 박스 {low:g}~{top:g}'
    if c.get('overlap'):
        # Only complete UTC four-hour periods before the box.
        step=rows[i][0]-rows[i-1][0];end=box[0][0]//14400*14400
        past=[r for r in rows[max(0,j-n-6*14400//step):j-n] if end-4*14400<=r[0]<end]
        m=14400//step
        if len(past)!=4*m or not any(min(r[3] for r in past[k:k+m])<=top and max(r[2] for r in past[k:k+m])>=low for k in range(0,len(past),m)):
            return 0,label+' · 이전 4시간봉 중첩 대기',None
    zone=w*c['zone']/100
    touch=[]
    for r in box:
        hi=r[2]>=top-zone;lo=r[3]<=low+zone
        if hi==lo:continue
        k=1 if hi else -1
        if not touch or touch[-1]!=k:touch.append(k)
    if len(touch)<3:return 0,label+' · 꼭짓점 3개 대기',None
    pad=w*.02
    for d in (1,-1):
        if c['direction']==(2 if d==1 else 1) or (x-b[1])*d<=0:continue
        edge=low if d>0 else top
        far=top if d>0 else low
        wick=min(a[3],b[3]) if d>0 else max(a[2],b[2])
        if kind==6:
            if w/low*100<c['wide'] or touch[-1]!=d:continue
            if not -zone<=(wick-edge)*d<=zone or not low<x<top:continue
            if not ((a[4]-a[1])*d<0 and (x-a[1])*d>=0 and (b[1]-a[4])*d<=0):continue
            stop=(min(edge,wick) if d>0 else max(edge,wick))-d*pad
            target=far-d*zone
        elif kind==7:
            q=rows[i-2]
            if (q[1]-far)*d>0 or (q[4]-far)*d<=0:continue
            if (a[4]-far)*d<0 or not -zone<=(wick-far)*d<=zone:continue
            if (x-a[4])*d<=0 or (b[1]-a[4])*d>zone:continue
            stop=wick-d*pad;target=x+3*(x-stop)
        else:
            if (a[4]-edge)*d>=0 or not low<x<top:continue
            stop=wick-d*pad;target=far-d*zone
        if (x-stop)*d>0 and (target-x)*d>0:
            return d,label+' · '+c['name'],[stop,target]
    return 0,label+' · 확인 봉 대기',None

def levels(c,z,entry):
    d=z[0];stop,target=z[6]
    if c['kind']==7:target=entry+3*(entry-stop)
    if not (0<d*(entry-stop)<=entry*c['sl']/100 and d*(target-entry)>0 and min(stop,target)>0):return None
    return stop,target

def delta_ok(c,stats,ts,d):
    row=next((r for r in stats if int(r['time'])==ts),None)
    if row is None:return False
    return d*(float(row['long_taker_size'])-float(row['short_taker_size']))>0
