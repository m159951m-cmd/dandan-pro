"""Read-only Gate candle view. No account, execution or strategy state."""
import threading,math
from PySide6.QtCore import Qt,QTimer,QPointF,QRectF,Signal
from PySide6.QtGui import QPainter,QColor,QPen
from PySide6.QtWidgets import QWidget
from bot import Gate
from rules import candle,now,stamp,intervals,crsi_series,is_crsi
import design as ui

def price(v):
    return f'{v:,.8f}'.rstrip('0').rstrip('.')

def prepare(raw,key,t):
    symbol,tf,n,cr=key
    step=intervals[tf]
    bars=sorted(candle(x) for x in raw if int(x['t'])<=t)
    if len(bars)<max(n+120,225) or any(b[0]-a[0]!=step for a,b in zip(bars,bars[1:])):
        raise ValueError('gap')
    if any(not (0<l<=min(o,c)<=max(o,c)<=h and math.isfinite(h)) for _,o,h,l,c,v in bars):
        raise ValueError('ohlc')
    closes=[r[4] for r in bars]
    extra=dict(crsi_series(closes)) if cr else {}
    gain=loss=0.
    series=[]
    for i in range(1,len(bars)):
        diff=closes[i]-closes[i-1]
        gain+=(max(0,diff)-gain)/min(i,n)
        loss+=(max(0,-diff)-loss)/min(i,n)
        if i>=len(bars)-120:
            series.append((*bars[i][:5],100*gain/(gain+loss) if gain+loss else 50.,extra.get(i)))
    return series

class Market(QWidget):
    received=Signal(object)
    def __init__(self,mode):
        super().__init__()
        self.mode=mode;self.key=None;self.data=[];self.busy=False;self.hover=None;self.asof=0
        self.failed=False;self.entry=None
        self.setMouseTracking(True);self.setMinimumSize(400,288)
        self.received.connect(self.accept)
        self.timer=QTimer(self);self.timer.timeout.connect(self.poll);self.timer.start(5000)
    def select(self,b):
        c=b['c'];cr=is_crsi(c)
        key=(c['coin'],c['tf'],14 if cr else c['rsi'],cr)
        self.entry=None if b.get('closePending') else (b.get('pos') or {}).get('entry')
        if key!=self.key:
            self.key=key;self.data=[];self.asof=0;self.hover=None;self.failed=False
            QTimer.singleShot(0,self.poll)
        self.update()
    def poll(self):
        if self.busy or not self.isVisible() or not self.key:return
        key=self.key;mode=self.mode;self.busy=True
        def read():
            try:
                raw=Gate(mode)('/candlesticks',public=True,interval=key[1],contract=key[0]+'_USDT',limit=501)
                t=now();data=prepare(raw,key,t)
            except Exception:t=0;data=[]
            try:self.received.emit((key,data,t))
            except RuntimeError:pass
        threading.Thread(target=read,daemon=True).start()
    def accept(self,result):
        self.busy=False;key,data,t=result
        if key!=self.key:self.poll();return
        self.failed=not data
        if data:self.data=data;self.asof=t
        self.update()
    def mouseMoveEvent(self,e):
        self.hover=e.position().x();self.update()
    def leaveEvent(self,e):
        self.hover=None;self.update()
    def paintEvent(self,e):
        p=QPainter(self)
        try:self.draw(p)
        finally:p.end()
    def draw(self,p):
        W=self.width();H=self.height()
        p.fillRect(self.rect(),QColor(ui.surface))
        if not self.key:return
        coin,tf,n,cr=self.key
        def text(x,y,s,col=None,size=12,b=False):
            f=p.font();f.setPixelSize(size);f.setBold(b);p.setFont(f);p.setPen(QColor(col or ui.muted))
            p.drawText(QPointF(x,y),s)
        def line(x,y,u,v,col,width=1,dash=False):
            p.setPen(QPen(QColor(col),width,Qt.DashLine if dash else Qt.SolidLine))
            p.drawLine(QPointF(x,y),QPointF(u,v))
        text(6,18,coin+' / USDT    '+tf,ui.fg,15,True)
        if not self.data:
            text(6,56,'시세 수신 지연 · 다시 조회 중' if self.failed else 'Gate 봉 데이터 조회 중…');return
        step=intervals[tf];last=self.data[-1][0]
        stale=self.failed or now()-self.asof>15 or now()>=last+2*step
        status='조회 지연' if stale else '진행 중' if now()<last+step else '마감'
        text(W-196,18,status+'   ·   '+stamp(self.asof,'%H:%M:%S')+' KST',ui.warn if stale else ui.accent)
        right=W-88;dx=max(5,(right-6)/120);rows=self.data[-min(120,int((right-6)/dx)):]
        dx=(right-6)/len(rows)
        ix=len(rows)-1 if self.hover is None else min(len(rows)-1,max(0,int((self.hover-6)/dx)))
        t,o,h,l,c,r,k=rows[ix]
        up=ui.accent;down='#ff7387' if ui.dark else '#d63552'
        text(6,39,'   '.join(a+' '+price(v) for a,v in zip('시고저종',(o,h,l,c))),up if c>=o else down,11 if W<550 else 12)
        top=51;bottom=int(H*.60);base=bottom+32;end=H-24
        lo=min(z[3] for z in rows);hi=max(z[2] for z in rows)
        pad=max((hi-lo)*.07,hi*.00001);lo-=pad;hi+=pad
        X=lambda i:6+(i+.5)*dx
        Y=lambda v:top+(hi-v)/(hi-lo)*(bottom-top)
        R=lambda v:end-v/100*(end-base)
        for j in range(5):
            v=hi-j*(hi-lo)/4;y=Y(v)
            line(6,y,right,y,ui.line)
            if abs(y-Y(rows[-1][4]))>15:text(right+6,y+4,price(float(f'{v:.7g}')),size=11)
        for i,(_,a,b,d,z,_,_) in enumerate(rows):
            col=up if z>=a else down
            line(X(i),Y(b),X(i),Y(d),col)
            p.fillRect(QRectF(X(i)-dx*.34,min(Y(a),Y(z)),dx*.68,max(1,abs(Y(a)-Y(z)))),QColor(col))
        if self.entry and lo<=self.entry<=hi:
            y=Y(self.entry);line(6,y,right,y,ui.warn,1,True)
            text(6,y-2,'평단 '+price(self.entry),ui.warn,11,True)
        v=rows[-1][4];y=Y(v);col=up if v>=rows[-1][1] else down
        line(6,y,right,y,col,1,True)
        p.fillRect(QRectF(right,y-9,88,18),QColor(ui.sub));text(right+4,y+4,price(v),col,11,True)
        violet='#bd9aff' if ui.dark else '#7545ce'
        text(6,bottom+21,f'RSI ({n})   {r:.2f}',violet,12,True)
        if cr and k is not None:text(138,bottom+21,f'CRSI (3,2,100)   {k:.2f}',ui.warn,12,True)
        p.fillRect(QRectF(6,R(70),right-6,R(30)-R(70)),QColor(ui.sub))
        for v in (30,70):
            line(6,R(v),right,R(v),ui.muted,1,True);text(right+6,R(v)+4,str(v),size=11)
        p.setRenderHint(QPainter.Antialiasing)
        for j,col in [(5,violet),(6,ui.warn)]:
            for i in range(1,len(rows)):
                a,b=rows[i-1][j],rows[i][j]
                if a is not None and b is not None:line(X(i-1),R(a),X(i),R(b),col,1.45)
        for i in [0,len(rows)//2,len(rows)-1]:
            text(max(6,X(i)-26),H-5,stamp(rows[i][0],'%H:%M'),size=11)
        if self.hover is not None:
            x=X(ix);line(x,top,x,end,ui.muted,1,True)
            left=max(5,min(x-55,right-111))
            p.fillRect(QRectF(left,H-21,112,21),QColor(ui.tint))
            text(left+6,H-6,stamp(t,'%m/%d %H:%M'),ui.fg,12,True)
