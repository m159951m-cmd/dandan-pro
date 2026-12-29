import sys,os,logging,time,json,math
from pathlib import Path
ROOT=Path(__file__).resolve().parent
os.chdir(ROOT)
if os.name=='nt':
    dlls=[os.add_dll_directory(str(ROOT/'runtime'/name)) for name in ('shiboken6','PySide6')]
    os.environ['QT_PLUGIN_PATH']=str(ROOT/'runtime/PySide6/plugins')
    os.environ['QT_QPA_PLATFORM_PLUGIN_PATH']=str(ROOT/'runtime/PySide6/plugins/platforms')
    import ctypes
    ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID('Dandan.Pro.Desktop')
try:
    from PySide6.QtCore import Qt,QTimer,QPointF,QRectF,QLockFile
    from PySide6.QtGui import QColor,QPen,QPainter,QPainterPath,QLinearGradient,QFont,QIcon,QPixmap
    from PySide6.QtWidgets import (QApplication,QWidget,QVBoxLayout,QHBoxLayout,QLabel,QPushButton,
        QSpinBox,QStackedWidget,QLineEdit,QCheckBox,QDialog,QMessageBox,QFrame,QScrollArea,QPlainTextEdit,QFileDialog)
    from core import *
except Exception as e:
    if os.name=='nt': ctypes.windll.user32.MessageBoxW(0,str(e),'Dandan',16)
    raise

BLUE='#2576f8';INK='#192432';GREY='#64748a';RED='#ea4e5b';GREEN='#00866d'
import design as ui
from marketview import Market,price as marketprice
css=ui.sheet()
def label(s='',size=14,color=INK,bold=False):
    w=QLabel(s);w.setTextFormat(Qt.PlainText);style(w,size,color,bold);return w
def style(w,size,color,bold=True):
    ui.font(w,size,color,bold)
def button(s,fn,name=''):
    b=QPushButton(s);b.setObjectName(name);b.clicked.connect(fn);b.setCursor(Qt.PointingHandCursor);return b
def row(parent,*items):
    h=QHBoxLayout();h.setSpacing(9)
    for w in items:
        if w is None:h.addStretch(1)
        else:h.addWidget(w)
    parent.addLayout(h)
    return h
def card(parent,stretch=0,pad=21):
    frame=QFrame();frame.setObjectName('card')
    l=QVBoxLayout(frame);l.setContentsMargins(pad,pad,pad,pad);l.setSpacing(10)
    parent.addWidget(frame,stretch)
    return l
def money(n):
    return f'{D(n):,.2f}'
def badge(w,c,bg):
    w.setStyleSheet('font-size:13px;font-weight:600;color:'+c+';background:'+bg+';border-radius:9px;padding:5px 10px')
def confirm(title,text):
    m=QMessageBox(QMessageBox.Warning,title,text)
    yes=m.addButton('확인',QMessageBox.AcceptRole)
    no=m.addButton('취소',QMessageBox.RejectRole)
    m.setDefaultButton(no);m.exec();return m.clickedButton()==yes
class Chart(QWidget):
    def __init__(self):
        super().__init__();self.data=[];self.cursor=None;self.setMinimumHeight(142);self.setMouseTracking(True)
    def leaveEvent(self,e):self.cursor=None;self.update()
    def mouseMoveEvent(self,e):self.cursor=e.position().x();self.update()
    def paintEvent(self,e):
        p=QPainter(self);p.setRenderHint(QPainter.Antialiasing)
        if len(self.data)<2:
            p.setPen(QColor(ui.muted));p.drawText(self.rect(),Qt.AlignCenter,'첫 거래 종료 후 그래프가 표시됩니다');p.end();return
        vals=[float(x[1]) for x in self.data]
        a,b=min(vals),max(vals);width=self.width()-85;h=self.height()-50
        def pt(i):return QPointF(5+i*width/(len(vals)-1),18+h*(b-vals[i])/max(b-a,.001))
        col=QColor(ui.accent if vals[-1]>=vals[0] else ui.down)
        f=p.font();f.setPixelSize(12);p.setFont(f)
        for i in range(4):
            y=int(18+i*h/3)
            p.setPen(QColor(ui.line));p.drawLine(5,y,width+8,y)
            p.setPen(QColor(ui.muted));p.drawText(width+18,y+4,f'{b-(b-a)*i/3:,.4f}')
        path=QPainterPath(pt(0))
        for i in range(1,len(vals)):path.lineTo(pt(i))
        p.setPen(QPen(col,2.2));p.drawPath(path)
        end=pt(len(vals)-1)
        path.lineTo(width+5,h+19);path.lineTo(5,h+19);path.closeSubpath()
        g=QLinearGradient(0,10,0,h+18);fade=QColor(col);fade.setAlpha(74);g.setColorAt(0,fade);fade.setAlpha(0);g.setColorAt(1,fade);p.fillPath(path,g)
        p.setPen(Qt.NoPen);p.setBrush(col);p.drawEllipse(end,4,4)
        p.setPen(QColor(ui.muted))
        for j in range(4):
            i=round(j*(len(vals)-1)/3);t=self.data[i][0]
            p.drawText(int(pt(i).x()-j*14),h+43,time.strftime('%H:%M' if self.data[-1][0]-self.data[0][0]<86400 else '%m/%d',time.gmtime(t+32400)))
        if self.cursor is not None:
            i=max(0,min(len(vals)-1,round((self.cursor-5)/width*(len(vals)-1))))
            q=pt(i);p.setPen(QPen(QColor('#92a3ba'),1,Qt.DashLine));p.drawLine(QPointF(q.x(),6),QPointF(q.x(),h+20))
            p.setPen(Qt.NoPen);p.setBrush(col);p.drawEllipse(q,5,5)
            rect=QRectF(max(0,min(width-130,q.x()-90)),2,185,28)
            p.setBrush(QColor(INK));p.drawRoundedRect(rect,8,8)
            p.setPen(QColor('white'));p.drawText(rect,Qt.AlignCenter,time.strftime('%m/%d %H:%M',time.gmtime(self.data[i][0]+32400))+'   '+money(self.data[i][1]))
        p.end()
from PySide6.QtWidgets import (QTabWidget,QFormLayout,QGridLayout,QComboBox,QDoubleSpinBox,QTableWidget,QTableWidgetItem,QHeaderView,QAbstractItemView,QDateTimeEdit,QDateEdit,QInputDialog,QCalendarWidget,QDialogButtonBox,QSplitter)
from PySide6.QtCore import QDate,QDateTime,QTime,QSize,Signal,Slot
from PySide6.QtGui import QTextCharFormat
import calendar,csv
def combo(options,index=0):
    w=QComboBox();w.addItems(options);w.setCurrentIndex(index);w.setMaxVisibleItems(14);return w
def number(x,l,h,d=0):
    w=QDoubleSpinBox() if d else QSpinBox()
    if d:w.setDecimals(d);w.setSingleStep(10**(-min(2,d)))
    w.setRange(l,h);w.setValue(x);w.setMinimumWidth(90);return w
def checkbtn(t,val):
    w=QCheckBox(t);w.setChecked(val);return w
def box(layout):
    w=QWidget();w.setLayout(layout);return w
def scroll(w):
    s=QScrollArea();s.setWidgetResizable(True);s.setWidget(w);s.setFrameShape(QFrame.NoFrame);return s
def info(t):return label(t,13,GREY)
def warn(t):QMessageBox.warning(None,'단단 PRO',str(t))
def plain(x):return f'{x:,.6f}'.rstrip('0').rstrip('.') if isinstance(x,float) else str(x)
def pct(x):return '—' if x is None else f'{x:+.2f}%'
def tone(x):return RED if x>0 else BLUE if x<0 else INK
def dt(t):return QDate.fromString(day(t),'yyyy-MM-dd')
class Item(QTableWidgetItem):
    def __lt__(self,o):return self.data(Qt.UserRole)<o.data(Qt.UserRole)
def grid():
    w=QTableWidget();w.setEditTriggers(QAbstractItemView.NoEditTriggers);w.setSelectionBehavior(QAbstractItemView.SelectRows);w.setSelectionMode(QAbstractItemView.SingleSelection)
    w.setShowGrid(False);w.verticalHeader().hide();w.verticalHeader().setDefaultSectionSize(45);w.horizontalHeader().setMinimumSectionSize(55);w.horizontalHeader().setStretchLastSection(True);w.setMinimumHeight(120);w.setHorizontalScrollMode(QAbstractItemView.ScrollPerPixel);return w
def fill(w,headers,rows,ids=None,colors=(),sort=True):
    old=selected(w);w.setSortingEnabled(False);w.clearContents();w.setColumnCount(len(headers));w.setHorizontalHeaderLabels(headers);w.setRowCount(len(rows))
    for i,r in enumerate(rows):
        for j,x in enumerate(r):
            text=plain(x) if x!=None else '—'
            it=Item(text);it.setToolTip(text);it.setData(Qt.UserRole,float(x) if isinstance(x,(float,int)) else -1e99 if x is None else text)
            if j==0:it.setData(Qt.UserRole+1,ids[i] if ids else str(i))
            if j in colors and isinstance(x,(float,int)):it.setForeground(QColor(ui.color(tone(x))))
            it.setTextAlignment(Qt.AlignVCenter|(Qt.AlignLeft if j==0 else Qt.AlignCenter))
            if headers[j]=='상태':
                col=ui.muted if text=='정지' else ui.warn if any(t in text for t in ('확인','대기','꺼짐')) else ui.accent
                it.setForeground(QColor(col));it.setText('●  '+text)
            if headers[j]=='종목':
                f=it.font();f.setBold(True);it.setFont(f)
            w.setItem(i,j,it)
    w.resizeColumnsToContents()
    for j in range(len(headers)):w.setColumnWidth(j,min(390,w.columnWidth(j)+6))
    if ids:w.selectRow(ids.index(old) if old in ids else 0)
    w.setSortingEnabled(sort)
def selected(w):
    it=w.item(w.currentRow(),0)
    return it.data(Qt.UserRole+1) if it else None
def download(w):
    name=QFileDialog.getSaveFileName(None,'현재 표 저장','Dandan.csv','CSV (*.csv)')[0]
    if not name:return
    def clean(t):return "'"+t if t.lstrip().startswith(('=','+','-','@')) and not re.fullmatch('[+-]?[0-9.]+',t) else t
    with open(name,'w',encoding='utf-8-sig',newline='') as f:
        a=csv.writer(f);a.writerow([w.horizontalHeaderItem(j).text() for j in range(w.columnCount())])
        for i in range(w.rowCount()):a.writerow([clean(w.item(i,j).text()) for j in range(w.columnCount())])
def entry_plan(b,bots):
    c=b['c']
    if type(c.get('splitEntry')) is not bool:return '분할 설정 누락 · 수정 후 저장 필요'
    base=c['cap']+(group_result(b,bots) if c['compound'] else 0)
    total=base*c['lev']
    mode=f'2분할 · 1차 {total/2:,.2f} + 2차 {total/2:,.2f}' if c['splitEntry'] else f'단일 진입 · 1차 100% {total:,.2f}'
    return mode+' USDT 목표'+(' (복리 반영)' if c['compound'] else '')

def tp_mode(c):
    return '시장가' if c.get('marketTP') is True else '지정가 (Post Only)'

class Edit(QDialog):
    def __init__(self,c):
        super().__init__();self.setWindowTitle('단단 PRO   ·   전략 설정');self.resize(855,min(690,QApplication.primaryScreen().availableGeometry().height()-50))
        l=QVBoxLayout(self);self.tabs=QTabWidget();self.c=c;self.fields={};self.rules={}
        self.kind=combo(names,c['kind']);self.kind.currentIndexChanged.connect(self.pick);row(l,label('봇 설계',22,INK,True),None,self.kind,button('기본값 불러오기',self.reset))
        l.addWidget(self.tabs);self.build(c)
        row(l,info('저장 후에도 자동으로 주문하지 않습니다.'),None,button('취소',self.reject),button('설정 저장',self.doneEdit,'primary'))
    def pick(self,*args):
        if self.kind.currentIndex()!=self.c['kind']:
            if confirm('전략 변경', '현재 입력한 조건을 선택한 전략의 기본값으로 바꿀까요?'):
                self.reset()
            else:
                self.kind.blockSignals(True);self.kind.setCurrentIndex(self.c['kind']);self.kind.blockSignals(False)
    def reset(self):
        c=template(self.kind.currentIndex())
        for k in ('coin','cap','lev'):c[k]=self.fields[k]()
        c['marketTP']=self.fields['marketTP']()
        if 'splitEntry' in self.fields and not is_patrick(c):
            c['splitEntry']=self.fields['splitEntry']()
        self.build(c)
    def build(self,c):
        self.tabs.clear();self.fields={};self.rules={};self.c=c
        def page(t):
            nonlocal form
            form=QFormLayout();form.setSpacing(12);form.setContentsMargins(22,16,22,16);form.setFieldGrowthPolicy(QFormLayout.AllNonFixedFieldsGrow);self.tabs.addTab(scroll(box(form)),t)
        def num(k,t,a=1,b=300,d=0):
            w=number(c[k],a,b,d);form.addRow(t,w);self.fields[k]=w.value
        def cb(k,t,items):
            w=combo(items,c[k]);form.addRow(t,w);self.fields[k]=w.currentIndex
        def tick(k,t):
            w=checkbtn(t,c[k]);form.addRow(w);self.fields[k]=w.isChecked
        form=None;page('기본')
        nm=QLineEdit(c['name']);nm.setMaxLength(32);form.addRow('봇 이름',nm);self.fields['name']=lambda:nm.text().strip()
        coin=combo(['BTC','ETH','SOL','XRP','DOGE','BNB','ADA','SUI']);coin.setEditable(True);coin.setCurrentText(c['coin']);form.addRow('USDT 무기한  ·  직접 입력 가능',coin);self.fields['coin']=lambda:coin.currentText().strip().upper().removesuffix('_USDT')
        tf=combo(list(intervals));tf.setCurrentText(c['tf']);self.timeframe=tf;form.addRow('실시간 기준 시간봉' if is_crsi(c) else '마감 기준 시간봉',tf);self.fields['tf']=tf.currentText
        cb('direction','거래 방향',['롱 + 숏','롱만','숏만']);num('cap','진입 증거금  USDT',1,1000000,2);num('lev',f'격리 배율  ·  1~{MAX_LEVERAGE}배',1,MAX_LEVERAGE)
        tp=QPushButton();tp.setCheckable(True);tp.setAutoDefault(False)
        tp.setCursor(Qt.PointingHandCursor);self.tpButton=tp
        def show_mode(on):
            tp.setText(tp_mode({'marketTP':on})+'    ⇄')
            tp.setToolTip('클릭하면 익절 방식이 바뀝니다. 설정 저장 후 적용됩니다.')
        tp.toggled.connect(show_mode);tp.setChecked(c.get('marketTP') is True);show_mode(tp.isChecked())
        form.addRow('익절 방식',tp);self.fields['marketTP']=tp.isChecked
        form.addRow(info('지정가는 미체결될 수 있습니다. 시장가는 봇이 실행 중일 때 목표 도달을 확인해 주문하며 수수료와 체결가 차이가 발생할 수 있습니다.'))
        c=dict(c);c.setdefault('wait',3);c.setdefault('splitEntry',False);c.setdefault('onStart',False)
        if not is_patrick(c):
            c.setdefault('fullEntry',False)
            tick('fullEntry','1차 주문 체결 방식 (FOK) · 1차 수량 전체 체결 또는 취소')
            form.addRow(info('최우선 상대 호가 지정가 · 테이커 수수료 발생 가능 · 실거래/테스트넷 전용\n해제 시 메이커 전용 · 부분 체결 시 잔여 취소 및 2차 미예약'))
            tick('splitEntry','2분할 진입  ·  50% + 50%  (롱·숏)')
            form.addRow(info('1차 전량 체결과 보호 확인 후 2차 지정가(GTC) 예약 · 가격별로 절반씩 계산\n연결이 끊기면 종료 후에도 예약이 남아 새 포지션이 열릴 수 있습니다. Gate에서 확인하세요.'))
        else:
            form.addRow(info('패트릭 박스 전략은 구조적 손절을 사용하므로 2분할 진입을 지원하지 않습니다.'))
        num('wait','메이커 진입 대기 초  ·  잔량 취소',1,10)
        form.addRow(info('선택한 방식은 CRSI·고정 목표가·박스 익절에 적용됩니다. 손절·시간·기타 종료는 시장가입니다.'))
        tick('compound','복리 · 실현 손익 합산 (끄면 기준액 고정)')
        form.addRow(info('진입마다 기준액 × 배율이 목표 명목액입니다. 사용 가능 증거금이 기준액보다 적으면 진입하지 않습니다.'))
        form.addRow(info('상단 전략을 선택하고 기본값 불러오기를 누르면 입력한 규칙을 교체합니다.'))
        if is_crsi(c):
            page('CRSI 실시간')
            hint=info('')
            def show_interval(v):
                hint.setText(f'진행 중인 {v} 봉 · Connors RSI (3, 2, 100) · 기본 탭에서 시간봉 변경')
            tf.currentTextChanged.connect(show_interval);show_interval(tf.currentText())
            form.addRow(hint)
            num('crLow','롱 진입 이하',.1,49.9,1)
            num('crHigh','숏 진입 이상',50.1,99.9,1)
            form.addRow(info('시작 직후에도 진입 가능 · 봇당 한 봉에 한 번 시도 · 미체결 시 시장가 전환 없음'))
            page('청산')
            c.setdefault('crExitLong',70.);c.setdefault('crExitShort',30.);c.setdefault('crFee',.075);c.setdefault('crSlip',.025)
            num('crExitLong','롱 익절 CRSI 이상',50.1,100,1)
            num('crExitShort','숏 익절 CRSI 이하',0,49.9,1)
            num('crFee','조회 실패·모의 시 편도 수수료 %',0,1,3)
            num('crSlip','시장가 청산 오차 여유 %',0,1,3)
            form.addRow(info('CRSI 기준에 닿아도 수수료와 청산 오차 여유를 뺀 예상 순손익이 0 USDT 이상일 때만 선택한 방식으로 익절을 주문합니다. 실거래는 Gate 체결 비용과 계정 테이커 요율을 우선합니다.'))
            num('sl','가격 기준 손절 %',.01,70,3)
            num('hold','최대 보유 분',3,1380)
        elif is_patrick(c):
            page('패트릭 박스')
            form.addRow(info('5분·15분봉 전용 · 급등락 후 상하단 교대 접촉 3회 이상\n'+['장악형 확인 후 반대편 경계 안쪽에서 익절','돌파 → 되돌림 → 방향 확인 · 손절 거리의 3배 목표','이탈 후 박스 복귀 · 반대편 경계 안쪽에서 익절'][c['kind']-6]))
            num('boxBars','박스 탐색 최대 봉 수',12,144)
            num('pole','직전 8봉 변동폭 / 박스 높이 최소',.1,5,2)
            num('zone','상하단 구역 폭 · 박스 높이 %',1,25,1)
            if c['kind']==6:num('wide','최소 박스 높이 %',.01,20,2)
            tick('overlap','이전 4시간봉과 가격대 중첩 확인')
            tick('delta','직전 봉 Gate 테이커 순수량 방향 확인')
            form.addRow(info('테이커 순수량은 봉 단위 근사치입니다. 백테스트는 델타를 제외합니다.'))
            page('청산')
            num('sl','진입 허용 최대 손절 거리 %',.01,20,3)
            num('hold','최대 보유 분',intervals[c['tf']]//60,1380)
            form.addRow(info('직전 고점·저점 바깥에 손절을 설정합니다. 분할 진입은 사용하지 않습니다.'))
        else:
            for key1,t in [('L','롱 진입'),('S','숏 진입')]:
                page(t);tick('any'+key1,'OR  ·  하나라도 충족하면 진입  (해제 시 모두 충족)')
                if is_rsi(c):form.addRow(info('마감 봉 기준으로 RSI를 비교합니다.'))
                else:form.addRow(info('사용할 조건을 체크하세요. 접촉 여부는 1 이상, 밴드 하단은 0%, 상단은 100%입니다.'))
                self.rules[key1]=[]
                for j in range(max(6,len(c[key1]))):
                    a,o,x=c[key1][j] if j<len(c[key1]) else [0,0,30]
                    enable=checkbtn(str(j+1),j<len(c[key1]));m=QComboBox()
                    for idx in (RSI_METRICS if is_rsi(c) else range(len(metrics))):m.addItem(metrics[idx],idx)
                    m.setCurrentIndex(max(0,m.findData(a)));op=combo(ops,o)
                    v=number(x,0,100,3) if is_rsi(c) else number(x,-1e8,1e8,6)
                    h=QHBoxLayout()
                    for z in (enable,m,op,v):h.addWidget(z)
                    form.addRow(h);self.rules[key1].append((enable,m,op,v))
                form.addRow(info('돌파는 직전 봉과 이번 봉을 비교합니다. 롱과 숏이 동시에 뜨면 건너뜁니다.'))
                if is_rsi(c):form.addRow(info('직전 8봉 최고/최저는 현재 마감 봉을 제외한 RSI입니다. 신호가 없으면 기다립니다.'))
            page('지표')
            for k,t in zip('rsi bb sd vol fast mid slow macf macs macsig vwap stoch atr change'.split(),['RSI','볼린저 기간','표준편차 배수','거래량 평균 및 돌파 기준 봉 수','EMA·SMA 단기','EMA·SMA 중기','EMA 장기','MACD 단기','MACD 장기','MACD 신호','VWAP 이동 기간','스토캐스틱 기간','ATR 기간','가격 변화 비교 봉 수']):
                if is_rsi(c) and k!='rsi':continue
                if k=='sd':num(k,t,.1,10,2)
                else:num(k,t,2,200)
            page('청산')
            tick('roi','익절·손절·추적 %를 증거금 수익률로 입력  (해제 시 가격 변화율)')
            num('tp','익절 %',.01,70,3);num('sl','손절 %',.01,70,3);num('trail','추적 폭 %  ·  0 끔',0,70,3)
            num('exitL','롱 종료 RSI 이상  ·  0 끔',0,100,1);num('exitS','숏 종료 RSI 이하  ·  0 끔',0,100,1)
            if not is_rsi(c):tick('center','볼린저 중앙선 도달 시 종료')
            num('hold','최대 보유 분',1,1380)
            form.addRow(info('추적 폭만큼 이익이 난 후 작동합니다. 시간·지표·추적 종료는 앱 실행이 필요합니다.'))
        page('운영 시간')
        if not is_crsi(c):
            tick('onStart','감시 시작 시 조건 충족하면 즉시 진입 시도')
            form.addRow(info('최근 마감 봉 기준 · 시작과 모바일 재개마다 한 번 검사합니다.\n첫 검사만 조건 재충족 대기를 건너뜁니다.'))
            if not is_patrick(c):tick('edge','조건이 해제된 뒤 다시 충족해야 진입  (해제 시 대기 후 매 봉 검사)')
        num('cool','재진입 대기 분',0,1440);num('limit','일일 진입 상한  ·  0 무제한',0,9999);num('lossN','연속 손실 횟수  ·  0 끔',0,100);num('rest','연속 손실 후 휴식 분',0,1440)
        dur=[0,30,60,180,360,-1,-2];w=combo(['직접 정지','30분','1시간','3시간','6시간','한국 자정','아래 시각까지'],dur.index(c['duration']));form.addRow('신규 진입 허용',w);self.fields['duration']=lambda:dur[w.currentIndex()]
        q=QDateTimeEdit(QDateTime.fromString(stamp(c['until'] or now()+3600),'yyyy-MM-dd HH:mm:ss'));q.setDisplayFormat('yyyy-MM-dd HH:mm');q.setCalendarPopup(True);form.addRow('종료 시각 KST',q)
        self.fields['until']=lambda:int(datetime.strptime(q.dateTime().toString('yyyy-MM-dd HH:mm'),'%Y-%m-%d %H:%M').replace(tzinfo=KST).timestamp()) if w.currentIndex()==6 else 0
        tick('finish','운영 만료 시 시장가 종료 시도  (해제 시 기존 포지션만 관리)')
    def doneEdit(self):
        c=self.c.copy();c.update({k:fn() for k,fn in self.fields.items()})
        if not c.get('marketTP'):c.pop('marketTP',None)
        if not c.get('fullEntry'):c.pop('fullEntry',None)
        for k,r in self.rules.items():c[k]=[[m.currentData(),o.currentIndex(),v.value()] for en,m,o,v in r if en.isChecked()]
        try:valid(c)
        except Exception as e:warn(e);return
        self.c=c;self.accept()
head=['순손익','수익률 %','거래 수','승률 %','MDD %','수익계수','기대값','수수료','펀딩','승','패','연승','연패','평균 이익','평균 손실','평균 보유 분']
def summ(tr,cap):return [round(v,5) if isinstance(v,float) else v for v in summary(tr,cap)]
def ledger(w,rows):
    fill(w,['종료 KST','봇','종목','방향','순손익','종료 사유','마지막 종료 주문','종료 주문 번호','진입 KST','진입가','종료가','기초 수량','배율','수수료','메이커 % 추정','펀딩','보유 분','진입 근거','계약 수','주문 번호'],[[stamp(r['end']),r['bot'],r['coin'],'롱' if r['d']>0 else '숏',r['net'],r['exit'],r.get('exitType','—'),r.get('exitOrder','—'),('—' if r.get('unknown') else stamp(r['start'])),r['entry'],r['out'],r['qty'],r['lev'],r['fees'],r.get('maker'),r['fund'],('—' if r.get('unknown') else round((r['end']-r['start'])/60,2)),r['why'],r.get('contracts','—'),r.get('order','—')] for r in rows[::-1]],colors=(4,))
    w.sortItems(0,Qt.DescendingOrder)
def enrich(b,r):return dict(r,bot=title(b),coin=b['c']['coin'],lev=b['c']['lev'])
def tiles(l,names):
    h=QHBoxLayout();l.addLayout(h);vals=[]
    for t in names:
        a=card(h,1,15);a.addWidget(info(t));x=label('—',20,INK,True);a.addWidget(x);vals.append(x)
    return vals
def updateTiles(vals,pairs):
    for x,(t,n) in zip(vals,pairs):x.setText(t);style(x,19,tone(n))
def plot(chart,rows,capital=0):
    val=capital;chart.data=[]
    if rows:chart.data=[(rows[0]['start'],val)]
    for r in rows:
        val+=r['net'];chart.data.append((r['end'],val))
    chart.update()
class TestPage(QWidget):
    event=Signal(object)
    def __init__(self):
        super().__init__();l=QVBoxLayout(self);self.config=template();self.name=label('',16,INK,True)
        self.period=combo(['내장 시세','최근 7일','최근 30일','최근 90일']);self.maker=number(.02,0,1,3);self.fee=number(.075,0,1,3);self.slip=number(.025,0,1,3)
        self.make=QPushButton('봇으로 저장');self.go=button('테스트 실행',self.run,'primary');self.edit=button('설정 변경',self.change);self.note=info('BTC·ETH 내장 시세  ·  12.16 ~ 12.22 KST  /  1분봉은 12.17부터')
        a=card(l);row(a,self.name,None,self.edit,self.period,self.go)
        row(a,info('메이커 %'),self.maker,info('테이커 %'),self.fee,info('시장가 오차 %'),self.slip,None,self.make,button('거래 CSV',lambda:download(self.table)))
        a.addWidget(self.note);self.setc(self.config)
        self.stats=tiles(l,['순손익 USDT','수익률','거래','승률','최대 낙폭'])
        a=card(l,1);self.chart=Chart();self.table=grid();a.addWidget(self.chart);a.addWidget(self.table,1)
        self.event.connect(self.receive)
    def setc(self,c):
        self.config=c;self.name.setText(c['name'][:15]+'  ·  '+c['coin']+'  '+c['tf'])
        if hasattr(self,'chart'):
            self.table.setRowCount(0);plot(self.chart,[]);self.note.setText('설정 변경됨 · 다시 실행하세요')
            for w in self.stats:w.setText('—')
    def change(self):
        d=Edit(self.config)
        if d.exec():self.setc(d.c)
    def run(self):
        c=self.config.copy();days=[0,7,30,90][self.period.currentIndex()];maker=self.maker.value()/100;fee=self.fee.value()/100;slip=self.slip.value()/100
        mx=9470*intervals[c['tf']]//86400
        if days>mx:
            if not confirm('Gate 조회 범위',f"요청한 {days}일은 최근 10,000봉 제한을 넘습니다. 준비 구간을 빼고 최근 {mx}일로 계산할까요?"):return
            days=mx
        for w in [self.go,self.edit,self.period,self.maker,self.fee,self.slip,self.make]:w.setEnabled(False)
        self.setc(c);self.note.setText('계산 중');daily=self.daily()
        def job():
            try:
                rows,t=history(Gate('live'),c,days,self.event.emit);tr=simulate(c,rows,t,fee,slip,daily,maker)
                self.event.emit((tr,stamp(t,'%m/%d %H:%M')+' ~ '+stamp(rows[-1][0]+intervals[c['tf']],'%m/%d %H:%M')+' KST'))
            except Exception as e:self.event.emit((None,explain(e)))
        threading.Thread(target=job,daemon=True).start()
    @Slot(object)
    def receive(self,x):
        if isinstance(x,str):self.note.setText(x);return
        for w in [self.go,self.edit,self.period,self.maker,self.fee,self.slip,self.make]:w.setEnabled(True)
        tr,txt=x
        if tr is None:self.note.setText(txt);return
        c=self.config;v=summary(tr,c['cap'])
        if is_crsi(self.config):txt='CRSI 종가 근사 · 장중 신호 제외 · '+txt
        if is_patrick(self.config):txt='델타 제외 · '+txt
        self.note.setText(txt+f'   ·   수수료 {v[7]:.4f} USDT   ·   메이커 전량 체결 가정 · 미체결·펀딩 제외')
        updateTiles(self.stats,[(f'{v[0]:+.4f}',v[0]),(pct(v[1]),v[1]),(str(v[2]),0),('—' if v[3] is None else f'{v[3]:.1f}%',0),(pct(v[4]),v[4])])
        plot(self.chart,tr,c['cap']);ledger(self.table,[enrich(dict(c=c,v=1),r) for r in tr])
def aggregate(rows,key):
    out=defaultdict(list)
    for r in rows:out[key(r)].append(r)
    return out
def totals(bots,lo='',hi='9999'):
    cap=sum(b['c']['cap'] for b in bots) or 1
    tr=sorted([enrich(b,r) for b in bots for r in b['hist'] if lo<=day(r['end'])<=hi],key=lambda r:r['end'])
    return tr,cap
def kpis(vals,tr,cap):
    v=summary(tr,cap);today=sum(r['net'] for r in tr if day(r['end'])==day(now()))
    updateTiles(vals,[(pct(today/cap*100),today),(pct(v[1]),v[0]),(f'{v[0]:+.4f}',v[0]),('—' if v[3] is None else f'{v[3]:.1f}%',0),(str(v[2]),0)])
class Bars(QWidget):
    def __init__(self):
        super().__init__();self.setMinimumHeight(150);self.data=[]
    def paintEvent(self,e):
        p=QPainter(self);p.setRenderHint(QPainter.Antialiasing)
        if not self.data:p.drawText(self.rect(),Qt.AlignCenter,'종료된 거래가 없습니다');p.end();return
        size=max(abs(x) for _,x in self.data) or 1;w=self.width()/len(self.data);mid=self.height()//2
        p.setPen(QColor('#bccada'));p.drawLine(0,mid,self.width(),mid)
        for i,(s,x) in enumerate(self.data):
            y=x/size*(mid-30);p.fillRect(QRectF(i*w+w*.16,mid-max(0,y),w*.68,abs(y)),QColor(ui.color(tone(x))))
            p.setPen(QColor(INK));p.drawText(QRectF(i*w,mid-y-(20 if y>=0 else 0),w,20),Qt.AlignCenter,f'{x:+.3f}')
            p.drawText(QRectF(i*w,self.height()-20,w,20),Qt.AlignCenter,s[-7:])
        p.end()
class Reports(QWidget):
    def __init__(self):
        super().__init__();self.data={};self.extra=[];self.sync='';self.signature=None;l=QVBoxLayout(self);a=card(l,0,14)
        self.bot=combo(['모든 봇']);self.bot.setMaximumWidth(225);self.bot.setMinimumWidth(160);self.when=combo(['전체','오늘','어제','7일','30일','90일','직접 지정'])
        self.lo=QDateEdit(dt(now()-86400*6));self.hi=QDateEdit(dt(now()))
        for w in (self.lo,self.hi):w.setCalendarPopup(True);w.setDisplayFormat('yyyy-MM-dd');w.setEnabled(False);w.dateChanged.connect(self.changed)
        row(a,self.bot,self.when,self.lo,self.hi,None,button('표 CSV',lambda:download(self.table)))
        self.seedPanel=QWidget()
        seedLayout=QVBoxLayout(self.seedPanel)
        seedLayout.setContentsMargins(0,0,0,0)
        self.seedTiles=tiles(seedLayout,['전체 시드 · USDT','기록 후 변화','오늘 시드 변화','오늘 실현 순손익','미실현 손익'])
        self.seedCaption=info('')
        self.seedCaption.setWordWrap(True)
        seedLayout.addWidget(self.seedCaption)
        self.seedChart=Chart()
        seedLayout.addWidget(self.seedChart)
        l.addWidget(self.seedPanel)
        self.k=tiles(l,['봇 오늘 수익률','봇 기간 수익률','봇 손익 USDT','승률','거래 수'])
        self.rates=info('');self.rates.setWordWrap(True);l.addWidget(self.rates)
        a=card(l,1,15);self.by=combo(['일별 손익','누적 손익','봇별 순위','방향별','시간대별','요일별','종목별','낙폭 %'])
        self.note=info('');self.note.setWordWrap(True);row(a,self.by,None,info('KST  ·  확정 순손익 기준'));a.addWidget(self.note)
        self.chart=Chart();self.bars=Bars()
        self.calendar=QTableWidget(6,7);self.calendar.setHorizontalHeaderLabels(list('월화수목금토일'));self.calendar.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.calendar.verticalHeader().setSectionResizeMode(QHeaderView.Stretch);self.calendar.verticalHeader().hide();self.calendar.setMinimumHeight(230);self.calendar.setStyleSheet("font-size:12px;")
        self.calendar.setEditTriggers(QAbstractItemView.NoEditTriggers);self.calendar.cellClicked.connect(self.onDate)
        self.month=dt(now());self.monthText=label('',15,INK,True)
        h=QHBoxLayout();h.addWidget(button('‹',lambda:self.moveMonth(-1)));h.addWidget(self.monthText);h.addWidget(button('›',lambda:self.moveMonth(1)));h.addStretch();self.monthline=box(h)
        self.table=grid()
        for w in [self.monthline,self.calendar,self.chart,self.bars,self.table]:a.addWidget(w,1 if w==self.table else 0)
        self.bot.currentIndexChanged.connect(self.render);self.when.currentIndexChanged.connect(self.changed);self.by.currentIndexChanged.connect(self.render);self.page=0;self.day="";self.render()
    def onDate(self,i,j):
        it=self.calendar.item(i,j)
        if it and it.data(Qt.UserRole):
            self.day=it.data(Qt.UserRole);self.render()
    def moveMonth(self,n):
        self.month=self.month.addMonths(n);self.day='';self.render()
    def changed(self,*_):
        for w in (self.lo,self.hi):w.setEnabled(self.when.currentIndex()==6)
        self.day='';self.render()
    def account(self,data,extra):
        stats=equity.stats(data,extra,now())
        keys=['value','change','delta','today','floating']
        pairs=[]
        for key in keys:
            v=stats.get(key)
            text='—' if v is None else f'{v:,.2f}' if key=='value' else f'{v:+,.4f}'
            pairs.append((text,0 if key=='value' else v or 0))
        updateTiles(self.seedTiles,pairs)
        points=stats['points']
        lines=['전체 USDT 선물 계좌 · 오늘 실현은 KST 종료 거래 합계(수동 포함)']
        if points:
            first=stats['start']
            lines.append(f"첫 기록 {stamp(first[0],'%m/%d %H:%M')}  {first[1]:,.2f} → {stats['value']:,.2f} USDT")
            lines.append('최근 조회 '+stamp(stats['at'],'%m/%d %H:%M:%S'))
            if 'since' in stats:lines.append('오늘 첫 조회 '+stamp(stats['since'],'%H:%M')+' 대비')
            lines.append('시드에 입출금·미실현 포함 · 그래프 최근 90일 시간별 마지막 조회')
        else:lines.append('계좌 시드 기록 대기')
        if data.get('closedError'):lines.append('종료 내역 일부 미확인')
        elif not data.get('closedAt'):lines.append('수동 내역 동기화 대기')
        self.seedCaption.setText('   ·   '.join(lines))
        self.seedChart.data=[(x[0],x[1]) for x in points]
        if points and points[0][0]>stats['start'][0] and stats['at']-stats['start'][0]<90*86400:
            self.seedChart.data.insert(0,stats['start'][:2])
        self.seedChart.setVisible(len(self.seedChart.data)>1)
        self.seedChart.update()
    def setup(self,bots,idx,extra=(),sync=''):
        self.seedPanel.setVisible(idx==2)
        self.extra=extra;self.sync=sync
        self.page=idx;self.data=bots
        sig=(idx,day(now()),len(extra),sync,[(k,len(b['hist']),b['archive']) for k,b in bots.items()])
        if self.signature==sig:return
        self.signature=sig;self.day='';old=self.bot.currentData();self.bot.blockSignals(True);self.bot.clear();self.bot.addItem('모든 봇' if idx in (3,4) else '전체 · 수동 포함',None)
        if idx in (2,5):
            self.bot.addItem('수동·기타','external');self.bot.addItem('모든 봇','botonly')
        for i,b in bots.items():self.bot.addItem(('기록  ' if b['archive'] else '')+title(b)+' · '+b['c']['coin']+'  '+i[:4],i)
        self.bot.setCurrentIndex(max(0,self.bot.findData(old)));self.bot.blockSignals(False);self.render()
    def render(self,*_):
        i=self.bot.currentData();bs={i:self.data[i]} if i in self.data else self.data
        bs={i:b for i,b in bs.items() if not b['archive'] or b['hist']}
        n=self.when.currentIndex();t=now();hi=day(t);lo=['',hi,day(t-86400),day(t-6*86400),day(t-29*86400),day(t-89*86400),self.lo.date().toString('yyyy-MM-dd')][n]
        if n==2:hi=lo
        if n==6:hi=self.hi.date().toString('yyyy-MM-dd')
        tr,cap=totals(bs.values(),lo,hi);kpis(self.k,tr,cap)
        today=sum(x['net'] for b in bs.values() for x in b['hist'] if day(x['end'])==day(t))
        self.k[0].setText(pct(today/cap*100));style(self.k[0],19,tone(today))
        cal=self.page==4;detail=self.page==5;rank=self.page==3
        self.by.setVisible(not(cal or detail or rank));self.calendar.setVisible(cal);self.monthline.setVisible(cal)
        j=2 if rank else self.by.currentIndex()
        self.chart.setVisible(not(cal or detail) and j in (1,7));self.bars.setVisible(not(cal or detail) and j not in (1,7))
        v=summ(tr,cap);pf='—' if v[5] is None else f'{v[5]:.2f}'
        msg=f'기준액 {cap:,.2f}  ·  MDD {v[4]:.2f}%  ·  수익계수 {pf}  ·  평균 {v[6] or 0:+.4f}  ·  수수료 {v[7]:.4f}  ·  펀딩 {v[8]:+.4f}'
        maker_rates=[x['maker'] for x in tr if x.get('maker') is not None]
        if maker_rates:msg+=f'  ·  거래별 메이커 비중 평균(추정) {sum(maker_rates)/len(maker_rates):.1f}%'
        if v[12]>=5:msg+='  ·  5회 이상 연속 손실 발생'
        if len(tr)>=30:msg+=f"  ·  최근 30건 승률 {summary(tr[-30:],cap)[3]:.1f}%"
        if tr:
            days=aggregate(tr,lambda r:day(r['end']))
            ret=[100*sum(x['net'] for x in v1)/cap for v1 in days.values()]
            msg+=f'  ·  거래일 평균 {sum(ret)/len(ret):+.2f}%  /  최고 {max(ret):+.2f}%  /  최저 {min(ret):+.2f}%'
            if v[0]>0 and v[7]>0:msg+=f'  ·  수수료 비중 {100*v[7]/(v[0]+v[7]):.1f}%'
        other=[r for r in self.extra if lo<=day(r['end'])<=hi]
        mixed=not i and self.page in (2,5)
        external=i=='external'
        self.rates.setVisible(mixed or external)
        if mixed or external:
            allrows=other if external else sorted(tr+other,key=lambda r:r['end'])
            self.k[3].setText(closed.rate(allrows));self.k[4].setText(str(len(allrows)))
            self.rates.setText(f'합산 {closed.rate(tr+other)}  ·  봇 {closed.rate(tr)} ({len(tr)}건)  ·  수동·기타 {closed.rate(other)} ({len(other)}건)  ·  수동·기타 순손익 {sum(x["net"] for x in other):+.4f} USDT   {self.sync}')
            if external:
                for x in self.k[:3]:x.setText('—')
                self.by.hide();self.bars.hide();self.chart.hide()
                self.note.setText('단단 PRO의 봇 기록과 일치하지 않는 Gate USDT 무기한 종료 내역입니다. 다른 앱 주문도 포함될 수 있습니다.')
                ledger(self.table,other);return
            if detail:tr=allrows
            msg='승률·거래 수는 수동 포함, 수익률·차트는 봇 기준  ·  '+msg
        self.note.setText(msg)
        if cal:
            y=self.month.year();m=self.month.month();self.monthText.setText(f'{y}년 {m}월   ·   날짜를 누르면 아래에 체결 내역이 표시됩니다.')
            self.calendar.clearContents();a=aggregate(tr,lambda r:day(r['end']))
            for k,week in enumerate(calendar.monthcalendar(y,m)):
                for j1,u in enumerate(week):
                    if not u:continue
                    d=f'{y:04}-{m:02}-{u:02}';x=sum(r['net'] for r in a[d]);it=QTableWidgetItem(str(u)+('  '+pct(100*x/cap) if a[d] else ''))
                    it.setForeground(QColor(ui.color(tone(x))));it.setData(Qt.UserRole,d);it.setTextAlignment(Qt.AlignCenter);self.calendar.setItem(k,j1,it)
            tr=[x for x in tr if day(x['end']).startswith(self.day or f'{y:04}-{m:02}')]
        if cal or detail:ledger(self.table,tr);return
        if j==2:
            rows=[]
            for versions in ranking_groups(bs):
                key1,b=versions[-1]
                members=[v for _,v in versions]
                arr,_=totals(members,lo,hi)
                amt=b['c']['cap']
                td=sum(x['net'] for v in members for x in v['hist'] if day(x['end'])==day(t))
                rows.append([b['c']['name']+' · '+key1[:4],b['c']['coin'],round(td/amt*100,4),*summ(arr,amt)])
            self.note.setText(self.note.text()+'  ·  같은 봇의 버전 합산, 수익률은 최신 버전 기준액 사용')
            fill(self.table,['봇','종목','오늘 %']+head,rows,colors=(2,3,4));self.table.sortItems(4,Qt.DescendingOrder)
            self.bars.data=sorted([(r[0].split(' ·')[0][:6],r[3]) for r in rows],key=lambda z:-z[1])[:9]
        else:
            f=lambda r:day(r['end'])
            if j==3:f=lambda r:'롱' if r['d']==1 else '숏'
            if j==4:f=lambda r:stamp(r['start'],'%H시')
            if j==5:f=lambda r:'월화수목금토일'[datetime.fromtimestamp(r['start'],KST).weekday()]+'요일'
            if j==6:f=lambda r:r['coin']
            groups=aggregate(tr,f);rows=[[k,*summ(v,cap)] for k,v in sorted(groups.items())]
            fill(self.table,['구분']+head,[['합계',*v]]+rows,colors=(1,2),sort=False)
            self.bars.data=[(r[0],r[1]) for r in rows[-10:]]
            if j==7:
                eq=peak=cap;self.chart.data=[]
                for r in tr:
                    eq+=r['net'];peak=max(eq,peak);self.chart.data.append((r['end'],100*(eq/peak-1)))
                self.chart.update()
            else:plot(self.chart,tr)
        self.bars.update()
def status(b):
    if b.get('run') and b.get('retryUntil'):return '복구 대기'
    if not b.get('watch') and not b.get('closePending') and (b.get('leg') or {}).get('phase')=='protecting':return '보호 상태 확인'
    if b.get('closePending'):return '종료 대조 대기'
    if b.get('leg') and not b.get('pos'):return '주문 확인 필요'
    if b.get('pos'):return ('롱' if b['pos']['d']==1 else '숏')+(' 관리' if b.get('watch') else ' 관리 꺼짐')
    return '감시 중' if b['run'] else '정지'
def execution_text(b):
    l=b.get('leg') or {}
    if not l.get('wanted') or not l.get('wantedFilled') or not b.get('unit') or b.get('closePending'):return ''
    mult=D(str(b['unit']));target=abs(D(l['wanted']));extra=abs(D(l.get('added',0)))
    filled=abs(D(l['wantedFilled']))-extra
    def fmt(q):return marketprice(q*mult)
    parts=[f"1차 체결 / 주문   {fmt(filled)} / {fmt(target)} {b['c']['coin']}"]
    if filled<target:parts.append('부분 체결 · 잔여 취소'+(' · 2차 미예약' if l.get('second') else ''))
    elif l.get('second'):
        if (l.get('rest') or {}).get('id'):parts.append('2차 예약 '+fmt(D(l['second']))+' '+b['c']['coin'])
        elif extra or l.get('restDone') is not None:parts.append('2차 체결 / 주문   '+fmt(extra)+' / '+fmt(D(l['second']))+' '+b['c']['coin'])
    return '    ·    '.join(parts)
def holding(b):
    return {} if b.get('closePending') else (b.get('pos') or {})
def delayed(b,ok):
    return bool(not ok or not b.get('watch') or b.get('errors') or b.get('retryUntil') or not 0<=now()-b.get('seen',0)<=20)
def unreal(b):
    if b.get("closePending"):return 0.
    p=b.get('pos');return p['d']*p.get('remain',p['qty'])*(p['mark']-p['entry']) if p else 0.
import updates
class ActiveStack(QStackedWidget):
    def minimumSizeHint(self):
        w=self.currentWidget()
        return w.minimumSizeHint() if w else QSize(0,0)
    def sizeHint(self):return self.minimumSizeHint()

class Desk(QWidget):
    updated=Signal(object)
    ipready=Signal(str)
    def __init__(self,mode):
        super().__init__();self.setObjectName('main');self.setWindowTitle('단단 PRO '+updates.VERSION+'   |   '+{'paper':'모의매매','testnet':'테스트넷','live':'실거래'}[mode]);self.setWindowIcon(QIcon('icon.ico'))
        area=QApplication.primaryScreen().availableGeometry();self.resize(min(1400,area.width()-20),min(910,area.height()-45));self.setMinimumSize(850,520);self.mode=mode;self.ok=False;self.data=fresh();self.bots={};self.total=None;self.closing=False;self.done=False
        h=QHBoxLayout(self);h.setContentsMargins(0,0,0,0);h.setSpacing(0)
        rail=QWidget();rail.setObjectName('rail');rail.setMinimumWidth(176);v=QVBoxLayout(rail);v.setContentsMargins(12,20,12,14);railScroll=scroll(rail);railScroll.setFixedWidth(188);railScroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff);h.addWidget(railScroll)
        self.brand=label('D',20,INK,True);self.brand.setFixedSize(35,35);self.brand.setAlignment(Qt.AlignCenter)
        row(v,self.brand,label('단단 PRO',19,INK,True),None);v.addSpacing(19)
        self.nav=[];self.titles=['홈','내 봇','통계 분석','봇 순위','수익 달력','거래 내역','백테스트','설정 · 백업']
        for i,t in enumerate(self.titles):
            b=button('  '+t,lambda _,i=i:self.showPage(i));b.setIconSize(QSize(20,20));b.setCheckable(True);b.setProperty('nav',True);self.nav.append(b);v.addWidget(b)
        v.addStretch();self.env=label({'live':'실거래','paper':'모의매매','testnet':'테스트넷'}[mode]);badge(self.env,RED if mode=='live' else BLUE,'#fff1f2' if mode=='live' else '#eaf3ff');v.addWidget(self.env)
        self.login=button('계좌 연결',self.connectAccount);v.addWidget(self.login);self.login.setVisible(mode!='paper')
        self.probe=button('계좌 진단',self.diagnose);v.addWidget(self.probe);self.probe.setVisible(mode!='paper')
        self.retryLeft=0
        self.retryTimer=QTimer(self);self.retryTimer.setSingleShot(True);self.retryTimer.timeout.connect(self.retryProbe)
        self.lastip=''
        self.ipready.connect(self.showip)
        self.ipbtn=button('공인 IP 확인',self.checkip);self.ipbtn.setVisible(mode!='paper');v.addWidget(self.ipbtn)
        v.addWidget(info('KST   /   v'+updates.VERSION))
        self.main=QVBoxLayout();h.addLayout(self.main,1);self.main.setContentsMargins(18,14,18,12)
        self.heading=label('',25,INK,True);self.balance=info('');self.addbtn=button('＋  봇 만들기',lambda:self.edit('new'),'primary')
        self.theme=button('',self.switchTheme)
        row(self.main,self.heading,None,self.balance,self.theme,self.addbtn)
        self.pages=ActiveStack();self.pageScroll=scroll(self.pages);self.main.addWidget(self.pageScroll,1);self.pages.setMinimumSize(864,620)
        home=QWidget();self.pages.addWidget(home);l=QVBoxLayout(home)
        l.setSpacing(13)
        self.kt=tiles(l,['오늘 수익률','누적 수익률','누적 손익 · USDT','전체 승률','전체 종료 거래'])
        self.rates=info('');self.rates.setWordWrap(True)
        panels=QHBoxLayout();panels.setSpacing(13);l.addLayout(panels,5)
        a=card(panels,62,18)
        self.periodHome=combo(['전체 기간','최근 7일','최근 30일'])
        row(a,label('봇 확정 손익',16,INK,True),None,self.periodHome,button('통계 보기',lambda:self.showPage(2)))
        self.homeSum=label('—',24,INK,True);a.addWidget(self.homeSum)
        self.chart=Chart();a.addWidget(self.chart,1);self.homeNote=info('');a.addWidget(self.homeNote)
        self.periodHome.currentIndexChanged.connect(lambda *_:self.refresh())
        a=card(panels,38,18);row(a,label('종목별 배정 기준액',16,INK,True),None,label('USDT',12,GREY,True))
        self.allocation=ui.Allocation();a.addWidget(self.allocation,1)
        a.addWidget(info('현재 등록된 봇 기준  ·  레버리지 적용 전'))
        a=card(l,4,16);row(a,label('봇 현황',17,INK,True),None,button('계좌 내역 갱신',self.historySync),button('봇 관리  →',lambda:self.showPage(1)))
        self.homeTable=grid();self.homeTable.setMinimumHeight(150);a.addWidget(self.homeTable);a.addWidget(self.rates)
        self.empty=button('첫 봇 만들기    ·    5분봉 RSI 30 / 70',lambda:self.edit('new'));a.addWidget(self.empty)
        self.homeTable.cellDoubleClicked.connect(lambda *_:self.showPage(1))
        manage=QWidget();self.pages.addWidget(manage);l=QVBoxLayout(manage);a=card(l,1,15)
        row(a,button('시작',lambda:self.action('start'),'primary'),button('중지',lambda:self.action('stop')),button('보유분 관리',lambda:self.action('manage')),button('보유 기록 확인',self.recheck),None,button('전체 시작',lambda:self.action('start',True)),button('전체 중지',lambda:self.action('stop',True),'stop'))
        self.table=grid();self.table.horizontalHeader().setStretchLastSection(False);a.addWidget(self.table,1)
        self.inspect=QWidget();strip=QHBoxLayout(self.inspect);strip.setContentsMargins(4,4,4,4);strip.setSpacing(24);self.inspect.setMaximumHeight(352)
        col=QVBoxLayout();col.setSpacing(3);strip.addLayout(col);self.metrics=[label('—',17,INK,True)]
        self.side=label('',13,BLUE,True);row(col,self.metrics[0],None,self.side)
        self.pl=label('—',25,INK,True);col.addWidget(info('미실현 손익  ·  USDT'));col.addWidget(self.pl)
        self.amount=label('—',16,INK,True);self.valueNow=label('—',14,INK,True)
        row(col,info('보유 수량'),None,self.amount);row(col,info('평가액  USDT'),None,self.valueNow)
        self.markLabel=label('—',14,INK,True)
        for name in ('최근 체결가','진입 평균가','2차 예약가','보호 손절가'):
            x=label('—',14,INK,True);row(col,info(name),None,x);self.metrics.append(x)
            if name=='최근 체결가':row(col,info('표시가'),None,self.markLabel)
        self.asof=info('');col.addWidget(self.asof)
        self.spark=Market(mode);strip.addWidget(self.spark,1);a.addWidget(self.inspect)
        self.staleTimer=QTimer(self);self.staleTimer.timeout.connect(lambda:self.refresh() if self.i==1 and any(b.get('pos') for b in self.bots.values()) else None);self.staleTimer.start(5000)
        self.fillLine=label('',14,BLUE,True);self.fillLine.setWordWrap(True);a.addWidget(self.fillLine)
        self.table.itemSelectionChanged.connect(self.detail);self.table.cellDoubleClicked.connect(lambda *_:self.quote())
        self.detailText=label('',14);self.detailText.setObjectName('detail');self.detailText.setWordWrap(True);a.addWidget(self.detailText)
        row(a,button('수정',lambda:self.edit('edit')),button('복제',lambda:self.edit('clone')),button('삭제',lambda:self.action('delete')),button('백테스트',self.tryBot),button('차트 · 지표',self.quote),None,button('개별 통계',self.statsBot))
        a=card(l,0,14);a.addWidget(label('활동 기록',16,INK,True));self.logs=QPlainTextEdit();self.logs.setReadOnly(True);self.logs.setMaximumHeight(104);a.addWidget(self.logs)
        self.report=Reports();self.pages.addWidget(self.report);self.test=TestPage();self.test.daily=lambda:self.data['daily'];self.pages.addWidget(self.test);self.test.make.clicked.connect(self.fromTest)
        settings=QWidget();l=QVBoxLayout(settings);self.pages.addWidget(settings)
        a=card(l,0,12);self.updated.connect(self.updateReply)
        self.repoFile=HOME/'updates.txt';self.versions=HOME/'versions'
        self.repo=QLineEdit(self.repoFile.read_text(encoding='utf8') if self.repoFile.exists() else updates.DEFAULT_REPO)
        self.repo.setPlaceholderText('https://github.com/아이디/공개저장소')
        self.up=button('업데이트 확인',self.lookup)
        row(a,label('앱 업데이트  ·  '+updates.VERSION,16,INK,True),self.repo,self.up,button('설치 폴더',self.folder))
        row(a,button('바탕화면 바로가기 만들기',self.desktopShortcut),info('설치 완료 시 단단 PRO 바로가기를 최신 버전에 연결합니다.'))
        self.ut=info('직접 관리하는 공개 GitHub Releases만 사용하세요. 키와 거래 기록은 전송하지 않습니다.');a.addWidget(self.ut)
        a=card(l,0,14);self.mobileText=info('미연결 · 개인 기기만 연결하세요')
        row(a,label('휴대폰 연결',16,INK,True),self.mobileText,None,button('연결 설정',self.pairPhone))
        self.switchLink=button('갤럭시 자동 인계 연결',self.connectGalaxy)
        self.peerStatus=info('같은 네트워크 · PC 앱 정상 종료 시 갤럭시로 인계')
        row(a,self.peerStatus,None,self.switchLink)
        self.permissionButton=button('모바일 재개 허용',self.permission)
        row(a,info('연결된 계좌에서 이전에 시작한 봇만 재개할 수 있습니다.'),None,self.permissionButton)
        a=card(l);a.addWidget(label('공통 안전 설정',18,INK,True));self.daily=number(1.,.1,20,2)
        self.lossMode=combo(['계좌 잔고 감소','봇 실현손익'])
        row(a,info('하루 손실 중단 기준 %'),self.daily,self.lossMode,button('적용',self.applyDaily),None)
        self.lossDetail=label('',15,BLUE,True);self.lossDetail.setWordWrap(True);a.addWidget(self.lossDetail)
        for s in ['한국 시간 기준 · 감시 중이거나 보유분이 있는 봇의 운용액을 합산합니다. 같은 봇의 복리 이익도 반영합니다.','잔고는 당일 첫 감시 이후 입출금을 포함합니다. 실현손익은 오늘 종료된 모든 봇 버전의 순손익만 합산합니다.','한도 도달 시 신규 진입 차단 · 기존 보유분 관리 유지 · 적용하면 한도 미만일 때 차단이 해제됩니다.','한 종목의 같은 방향은 한 봇만 보유합니다. 거래소 수동 주문과 다른 봇을 함께 사용하지 마세요.','수익률 = 종료된 거래의 순손익 ÷ 선택한 봇 버전별 최초 기준액 합계. 미실현 손익은 별도입니다.']:
            a.addWidget(info(s))
        a=card(l);a.addWidget(label('기록과 계정',18,INK,True))
        row(a,button('기록 백업',self.backup),button('복원',self.restore),button('저장 키 삭제',self.clearKey),None)
        a.addWidget(info('백업에는 API 키가 포함되지 않습니다. 모든 봇을 정지하고 보유분이 없을 때만 백업·복원하세요.'))
        a.addWidget(info('환경 전환은 앱을 종료하고 다시 실행하세요. 모의매매는 계좌나 키 없이 이용할 수 있습니다.'))
        a.addWidget(info(str(HOME)));l.addStretch()
        self.lossBar=label('',13,BLUE,True);self.lossBar.setWordWrap(True);self.main.addWidget(self.lossBar)
        self.bottom=info('');self.main.addWidget(self.bottom)
        self.worker=Worker(mode);self.worker.posted.connect(self.receive);self.applyTheme();self.showPage(0);self.refresh()
        self.thread=threading.Thread(target=self.worker.loop,daemon=True);self.thread.start()
    def applyTheme(self):
        ui.apply(ui.dark)
        self.theme.setText('라이트 모드' if ui.dark else '다크 모드')
        self.brand.setStyleSheet('background:'+ui.accent+';color:'+ui.on+';border-radius:11px;font-size:22px;font-weight:bold')
        badge(self.env,ui.up if self.mode=='live' else ui.accent,ui.alert if self.mode=='live' else ui.tint)
    def switchTheme(self):
        ui.dark=not ui.dark
        ui.settings.setValue('night',ui.dark);self.applyTheme();self.showPage(self.i)
    def syncDaily(self):
        self.daily.setValue(self.data['daily'])
        self.lossMode.setCurrentIndex(int(self.data.get('lossMode')=='realized'))
    def applyDaily(self):
        if not self.ok:return warn('먼저 계좌를 연결하세요.')
        if not confirm('일일 손실 기준 적용','현재 기준으로 다시 계산합니다. 한도 미만이면 기존 차단이 해제되고 감시 중인 봇이 다시 주문할 수 있습니다. 적용할까요?'):return
        self.worker.send('daily',self.daily.value(),('balance','realized')[self.lossMode.currentIndex()])
    def showPage(self,i):
        for j,b in enumerate(self.nav):b.setChecked(j==i);b.setIcon(ui.icon(j,j==i))
        self.i=i;self.heading.setText('자산 개요' if i==0 else self.titles[i]);self.pages.setCurrentIndex([0,1,2,2,2,2,3,4][i])
        self.pages.updateGeometry();self.pageScroll.verticalScrollBar().setValue(0)
        if i==7:self.syncDaily()
        self.refresh()
    def historySync(self):
        if not self.ok or self.mode=='paper':warn('실거래 또는 테스트넷 계좌를 먼저 연결하세요.');return
        self.worker.send('history');self.bottom.setText('Gate 종료 내역 조회 중')
    def updatePermission(self):
        rec=self.worker.relay.rec
        self.permissionButton.setEnabled(bool(self.ok and rec))
        self.permissionButton.setText('모바일 재개 해제' if rec and rec.get('resume') else '모바일 재개 허용')
    def connectGalaxy(self):
        if not self.ok or self.mode=='paper':return warn('먼저 같은 실거래 또는 테스트넷 계좌를 연결하세요.')
        peer=self.worker.desktop
        path=''
        if not peer:
            path=QFileDialog.getOpenFileName(self,'갤럭시 연결 파일 선택','DandanPair.json','JSON (*.json)')[0]
            if not path:return
        host,ok=QInputDialog.getText(self,'기기 연결','갤럭시의 와이파이 IP 또는 핫스팟 게이트웨이 IP')
        if not ok:return
        if confirm('자동 인계 연결','갤럭시의 봇 설정과 기록을 PC에 적용합니다. 실행 중인 봇은 실거래를 이어갑니다. 이후 이 PC에서 계좌 연결 시 자동으로 인수합니다.'):
            self.worker.send('pair_pc',host,path)
    def permission(self):
        rec=self.worker.relay.rec
        if not rec:return
        enable=not rec.get('resume')
        if enable:
            if not confirm('모바일 재개 허용',self.env.text()+' · 이 계좌에 연결된 소유자 Google 계정으로 로그인한 기기에서 이전에 시작한 봇을 PC 승인 없이 재개할 수 있습니다. 신호가 발생하면 주문합니다. 다시 연결하면 이 권한은 초기화됩니다.'):return
            if self.mode=='live' and QInputDialog.getText(self,'실거래 권한 확인','실제 자금으로 거래합니다. LIVE를 입력하세요.')!=('LIVE',True):return
        self.worker.relay.configure('permission',enable,rec['uid'])
    def pairPhone(self):
        if not self.ok:warn('계좌 연결 또는 모의매매 환경이 필요합니다.');return
        dlg=QDialog(self);dlg.setWindowTitle('단단 모바일 · '+self.env.text());v=QVBoxLayout(dlg)
        v.addWidget(label('내 갤럭시 연결',20,INK,True));v.addWidget(info('https://dandan-pro.web.app 설정에서 코드를 발급하세요.'))
        site=QLineEdit('dandan-pro');site.setReadOnly(True);site.setPlaceholderText('Firebase 프로젝트 ID')
        code=QLineEdit();code.setPlaceholderText('5분 유효 연결 코드');code.setEchoMode(QLineEdit.Password)
        v.addWidget(site);v.addWidget(code);v.addWidget(info('전송 항목  ·  봇 이름, 최근 잔고, 포지션, 거래·수익 통계 및 오류 분류'))
        hint=info('휴대폰 설정에서 발급한 16자리를 입력하세요. 하이픈과 공백은 생략해도 됩니다.')
        v.addWidget(hint)
        unlink=button('연결 해제',lambda:dlg.done(2))
        unlink.setVisible(bool(self.worker.relay.rec))
        cancel=button('취소',dlg.reject)
        connect=button('연결',dlg.accept,'primary')
        row(v,unlink,None,cancel,connect)
        for btn in (unlink,cancel,connect):btn.setAutoDefault(False)
        connect.setDefault(True)
        def token_value():return re.sub(r'[-\s]+','',code.text()).upper()
        def changed():
            raw=token_value();valid=bool(re.fullmatch('[0-9A-F]{16}',raw))
            connect.setEnabled(valid);unlink.setEnabled(not code.text())
            hint.setText('입력 완료 · Enter 또는 연결을 누르세요.' if valid else
                         '숫자와 영문 A~F만 입력하세요.' if re.search('[^0-9A-F]',raw) else
                         f'연결 코드 {len(raw)} / 16자리 · 하이픈과 공백은 생략 가능합니다.')
        code.textChanged.connect(changed);changed();code.setFocus()
        choice=dlg.exec()
        if choice==2 and not code.text() and self.worker.relay.rec:
            if confirm('연결 해제','이 PC의 연결 정보를 삭제할까요? 서버 기록 삭제는 휴대폰에서 할 수 있습니다.'):self.worker.relay.configure('unlink')
        if choice==1:
            siteId=mobile.project(site.text().strip());token=token_value()
            if not re.fullmatch('[0-9A-F]{16}',token):warn('16자리 연결 코드를 확인하세요.');return
            if confirm('전송 승인',siteId+'.web.app에 연결할까요? 계좌 요약을 전송하며 이 사이트에서 신규 진입을 중지할 수 있습니다.'):
                self.mobileText.setText('연결 중');self.worker.relay.configure('pair',siteId,token)
    def recheck(self):
        i=selected(self.table);b=self.bots.get(i)
        if not self.ok or self.mode=='paper':warn('Gate 계좌 연결 후 사용하세요.');return
        if not b or not b.get('pos'):warn('보유 기록이 남은 봇을 선택하세요.');return
        if confirm('보유 기록 확인',title(b)+' · '+key(b)+'\nGate 조회만 합니다. 주문과 취소는 하지 않습니다.\n롱·숏, 일반·조건 주문이 모두 없고 종료 내역이 일치하면 로컬 기록을 백업하고 종료 거래로 반영합니다.\n2차 체결은 진입 시각·계약 수량이 맞는 후보가 하나일 때만 평단 차이 1호가까지 허용합니다.'):
            self.bottom.setText('Gate 보유 기록 확인 중')
            self.worker.send('recheck',i)
    def checkip(self):
        self.ipbtn.setEnabled(False)
        def job():
            from bot import check_ipv4
            try:value=check_ipv4()
            except Exception:value=''
            self.ipready.emit(value)
        threading.Thread(target=job,daemon=True).start()
    def showip(self,value):
        self.ipbtn.setEnabled(True)
        if not value:
            warn('공인 IPv4 확인 실패 · 인터넷 연결을 확인하세요.');return
        status='이번 실행 중 이전 조회와 '+('같습니다.' if value==self.lastip else '달라졌습니다.') if self.lastip else '이번 실행 첫 조회입니다.'
        self.lastip=value
        msg=QMessageBox(self);msg.setWindowTitle('핫스팟 · 공인 IPv4')
        msg.setText(value+'  ·  '+status)
        msg.setInformativeText('ipify 기준이며 Gate 접속 IP와 다를 수 있습니다. 사용 중인 키의 허용 IP와 비교하세요. 변경 후 최대 5분 뒤 계좌 진단을 다시 실행하세요.')
        copybtn=msg.addButton('IP 복사',QMessageBox.ActionRole)
        msg.addButton(QMessageBox.Close);msg.exec()
        if msg.clickedButton()==copybtn:QApplication.clipboard().setText(value)
    def retryProbe(self):
        if self.closing or self.done or not self.ok or any(active(b) for b in self.bots.values()):
            self.retryLeft=0;self.bottom.setText('자동 진단 종료 · 운영 또는 연결 상태 확인');return
        self.retryLeft-=1
        self.worker.send('probe',self.retryContract,True)
    def diagnose(self):
        self.retryTimer.stop();self.retryLeft=0
        c=self.current() if self.i==1 else None
        contract=key(c) if c else C
        self.bottom.setText(contract+' 읽기 전용 검사 중')
        self.worker.send('probe',contract)
    def desktopShortcut(self):
        self.ut.setText(updates.shortcut_status(ROOT,updates.VERSION))
    def folder(self):
        self.versions.mkdir(exist_ok=True);os.startfile(str(self.versions))
    def lookup(self):
        try:repo=updates.repo_name(self.repo.text())
        except RuntimeError as e:warn(e);return
        if self.ok:self.worker.send('update',repo)
        else:self.doUpdate(repo)
    def doUpdate(self,repo,release=None):
        self.setEnabled(False)
        self.ut.setText('검증 및 설치 중…' if release else 'GitHub 조회 중…')
        threading.Thread(target=lambda:self.updated.emit(updates.run_update(repo,self.versions,release)),daemon=True).start()
    @Slot(object)
    def updateReply(self,x):
        self.setEnabled(True);typ,val=x
        if typ=='error':self.ut.setText(val);return
        if typ=='installed':
            msg='설치 완료 · '+updates.shortcut_status(val,val.name.split('-')[0])
            self.ut.setText(msg)
            try:os.startfile(str(val))
            except OSError:pass
            QMessageBox.information(self,'설치 완료',msg+'\n이 창을 닫고 새 버전 폴더의 Dandan.exe를 실행하세요.\n'+str(val));return
        repo=updates.repo_name(self.repo.text())
        self.ut.setText('현재 최신 버전입니다.' if not val else '새 버전  '+val[1])
        if not self.repoFile.exists() or self.repoFile.read_text(encoding='utf8')!=repo:
            if not confirm('배포처 확인',repo+' 을 신뢰하는 배포처로 저장할까요? 이 저장소의 소유자가 프로그램을 변경할 수 있습니다.'):return
            save(self.repoFile,repo.encode())
        if val and confirm('업데이트 설치',repo+' 에서 '+val[1]+' 버전을 받아 별도 폴더에 설치할까요?\nGitHub SHA-256 대조 후 저장합니다. 자동 실행하지 않습니다.'):
            self.doUpdate(repo,val)
    def connectAccount(self):
        if self.ok:return
        w=QDialog(self);w.setWindowTitle('Gate API v4   ·   '+self.env.text());l=QVBoxLayout(w);w.setMinimumWidth(455)
        l.addWidget(label('USDT 무기한 · 클래식 양방향 전용',18,INK,True))
        l.addWidget(info('조회와 선물 주문 권한만 사용하세요. 출금 권한은 끄세요.'))
        fields=[]
        for t in ['API Key','API Secret']:
            f=QLineEdit();f.setEchoMode(QLineEdit.Password);f.setPlaceholderText(t);l.addWidget(f);fields.append(f)
        remember=checkbtn('개인 PC의 Windows 계정에 암호화 저장',False);l.addWidget(remember)
        stored=button('저장 키 사용',lambda:w.done(2));stored.setEnabled(keyfile(self.mode).exists())
        row(l,stored,None,button('취소',w.reject),button('연결',w.accept,'primary'))
        n=w.exec()
        if n:self.worker.send('login',None if n==2 else [f.text().strip() for f in fields],n==1 and remember.isChecked());self.bottom.setText('계좌 확인 중')
    def clearKey(self):
        if self.mode!='paper' and confirm('저장 키 삭제','이 환경의 PC 저장본만 삭제할까요? 현재 연결은 유지됩니다.'):keyfile(self.mode).unlink(missing_ok=True)
    def backup(self):
        if not self.ok or any(active(b) for b in self.bots.values()):warn('연결 후 운영과 보유분이 모두 없을 때 가능합니다.');return
        path=QFileDialog.getSaveFileName(self,'백업','DandanBackup.json','JSON (*.json)')[0]
        if path:persist(Path(path),dict(self.data,source=self.worker.path.stem))
    def restore(self):
        path=QFileDialog.getOpenFileName(self,'같은 계정의 직접 만든 백업 선택','','JSON (*.json)')[0]
        if path and confirm('복원','현재 기록을 백업 시점으로 돌립니다. 신뢰할 수 있는 본인 백업만 선택하세요.'):self.worker.send('restore',path)
    def current(self):
        i=selected(self.table);return self.bots.get(i)
    def detail(self):
        b=self.current()
        self.inspect.setVisible(bool(b))
        summary=execution_text(b) if b else ''
        self.fillLine.setText(('마지막 기록  ·  ' if b and delayed(b,self.ok) else '')+summary)
        self.fillLine.setVisible(bool(summary))
        if not b:return self.detailText.setText('목록에서 봇을 선택하세요.')
        l=b.get('leg') or {};position=b.get('pos') or {}
        reserve=l.get('reserveAt') if (l.get('rest') or {}).get('id') else None
        stop=l.get('sl') if l.get('ids') else None
        def numtext(v):
            if not v or b.get('closePending'):return '—'
            return format(D(str(v)),',.8f').rstrip('0').rstrip('.')
        for w,t in zip(self.metrics,[b['c']['coin']+'  '+b['c']['tf'],numtext(b.get('px')),numtext(position.get('entry')),numtext(reserve),numtext(stop)]):
            w.setText(t)
        self.spark.select(b)
        pos=holding(b);old=delayed(b,self.ok)
        qty=pos.get('remain',pos.get('qty',0))
        self.amount.setText(marketprice(qty)+' '+b['c']['coin'] if pos else '—')
        self.markLabel.setText(numtext(pos.get('mark')))
        self.valueNow.setText(f"{qty*pos['mark']:,.2f}" if pos else '—')
        self.side.setText(('롱' if pos['d']==1 else '숏')+f"  {b['c']['lev']}×" if pos else '확인 필요' if b.get('closePending') or l else '보유 없음')
        style(self.side,14,GREEN if pos and pos['d']==1 else RED if pos else GREY)
        self.pl.setText(f'{unreal(b):+,.5f}' if pos else '—')
        style(self.pl,25,GREY if old else GREEN if unreal(b)>0 else RED if unreal(b)<0 else INK)
        self.asof.setText(('마지막 기록  ' if old else '봇 시세  ')+stamp(b['seen'],'%m/%d %H:%M:%S') if b.get('seen') else '봇 시세 대기')
        style(self.asof,12,ui.warn if old else GREY)
        self.spark.setToolTip('Gate 체결가 기준 · 봉 시작 시각 KST · 진행 중인 봉은 값이 바뀝니다. 봇 신호와 조회 시점이 다를 수 있습니다.')
        self.inspect.setToolTip('최근 조회한 기록입니다. 현재 주문 상태는 Gate에서 확인하세요.')
        c=b['c'];p=b.get('pos');text=b['note']+'   ·   신호 '+str(b.get('signals',0))+'회'
        if b.get('run') and b.get('retryUntil'):
            return self.detailText.setText('자동 복구 대기 · 신규 주문 보류 · 최대 120초\n'+b['note'])
        if b.get('closePending'):
            return self.detailText.setText('최근 조회에서 해당 방향 잔량 0 · 종료 손익 미확정 · 신규 진입 차단\nGate에서 포지션과 일반·조건 주문이 없는지 확인 후 보유 기록 확인을 누르세요.\n'+b['note'])
        if not p:text=entry_plan(b,self.bots)+' · '+text
        text='익절 '+tp_mode(c)+' · '+text
        if c.get('fullEntry'):text+='  ·  1차 FOK' if self.mode!='paper' else '  ·  모의 FOK 미반영'
        if is_crsi(c):text+=f" · CRSI {b.get('rsi',0):.2f} · 진입 롱 ≤ {c['crLow']:g} / 숏 ≥ {c['crHigh']:g} · 익절 롱 ≥ {c.get('crExitLong',70):g} / 숏 ≤ {c.get('crExitShort',30):g}"
        if b.get('expiry'):text+='   /   만료 '+stamp(b['expiry'])
        if p:text+='   ·   '+('마지막 보유 기록 · Gate 확인 필요' if old else '표시가 기준 · 수수료 제외')
        elif is_crsi(c):text+=f"\n가격 기준 손절 {c['sl']:g}% · 최대 {c['hold']}분 · 예상 비용 반영 후 순손익 ≥ 0일 때 CRSI 익절"
        elif is_patrick(c):text+=f"\n{names[c['kind']]} · 최대 손절 거리 {c['sl']}% · 최대 {c['hold']}분"
        else:text+=f"\n가격 기준 익절 {value(c,'tp')*100:.3f}%    손절 {value(c,'sl')*100:.3f}%    최대 {c['hold']}분    재진입 {c['cool']}분"
        if b.get('seen'):text+='   /   최근 시세 '+stamp(b['seen'],'%H:%M:%S')
        if is_crsi(c) and p and l.get('feeInfo'):text+='\n'+l['feeInfo']
        if is_patrick(c) and p and p.get('boxLevels'):
            stop,target=p['boxLevels']
            return self.detailText.setText(text+f'\n박스 손절 {stop:.8g} · 익절 목표 {target:.8g}')
        if c.get('splitEntry'):
            leg=b.get('leg') or {}
            target=c['cap']*c['lev']/2
            stage=f'목표 각 {target:,.2f} USDT' if not c['compound'] else '복리 기준 50% + 50%'
            if leg.get('entry'):
                unit=float(b.get('unit',0))
                first=abs(float(leg.get('wantedFilled',leg.get('n',0))))-float(leg.get('added',0))
                stage=f"1차 {first*unit*float(leg.get('firstPrice',leg.get('limit',leg['entry']))):.2f} USDT"
                if leg.get('rest'):
                    stage+=(' · 2차 예약' if leg['rest'].get('id') else ' · 2차 확인 중')+f" {unit*float(leg['second'])*float(leg['reserveAt']):.2f} USDT @ {leg['reserveAt']}"
                elif leg.get('added'):stage+=f" · 2차 체결 {leg['added']} / {leg.get('second','—')}계약"
                elif leg.get('restDone') is not None:stage+=' · 2차 종료 (미체결)'
                elif leg.get('addAt'):stage+=' · 기존 IOC 기준 '+leg['addAt']
                elif leg.get('reserveAt') or leg.get('adding'):stage+=' · 추가 확인 중'
                else:stage+=' · 부분 체결, 추가 없음'
            return self.detailText.setText(text+'\n2분할 · '+stage+' · 보호 손절 '+str(leg.get('sl','—')))
        self.detailText.setText(text+'\n손절·시간·기타 종료 시장가')
    def action(self,cmd,allbots=False):
        ids=[i for i,b in self.bots.items() if not b['archive'] and (cmd!='start' or not active(b))] if allbots else [selected(self.table)]
        if not ids or not ids[0]:return
        if cmd=='delete' and not confirm('봇 삭제','거래 기록은 보존하고 운영 목록에서 제거할까요?'):return
        if cmd=='manage' and not self.current().get('leg') and not self.current().get('pos'):warn('관리할 보유분이 없습니다.');return
        if cmd in ('start','manage'):
            report=[]
            for i in ids:
                b=self.bots[i];c=b['c'];report.append(f"{title(b)}   {c['coin']} {c['tf']}   {c['cap']:g} USDT   {c['lev']}배   손절 {value(c,'sl')*100:.3f}%")
                report.append('익절 방식 · '+tp_mode(c))
                if cmd=='start':report.append(entry_plan(b,self.bots))
                report.append('1차 FOK · 전량 체결 또는 취소 · 테이커 비용 가능' if c.get('fullEntry') else '1차 Post Only · 부분 체결 가능')
                if is_crsi(c):
                    report.append(f"CRSI {c['tf']} 실시간 · 진입 롱 ≤ {c['crLow']:g} / 숏 ≥ {c['crHigh']:g} · 익절 롱 ≥ {c.get('crExitLong',70):g} / 숏 ≤ {c.get('crExitShort',30):g} · 봉당 1회 시도")
                if is_rsi(c):
                    report.append(f"  {names[c['kind']]} · RSI {c['rsi']} · 익절 {value(c,'tp')*100:.3f}% · 재진입 대기 {c['cool']}분 · 일일 횟수 {c['limit'] or '무제한'}")
                    if self.mode=='live':report.append('  신규 RSI 전략의 내장 시세 테스트에서 손실 발생. 실제 체결 미검증.')
                if c.get('splitEntry'):
                    report.append(('실현 손익 포함 2분할' if c['compound'] else f"각 {c['cap']*c['lev']/2:,.2f} USDT 목표")+' · 2차 GTC 지정가 · 연결 중단 시 포지션 종료 후에도 예약이 남을 수 있습니다.')
                if is_patrick(c):report[-1]+= ' (최대 거리 · 박스 기준)'
                if cmd=='start' and c.get('onStart'):report[-1]+=' · 시작 즉시 진입 가능'
            if self.mode!='paper':
                msg='신규 주문 없이 보유분만 관리하며 종료 주문을 보낼 수 있습니다.' if cmd=='manage' else '지정한 조건에 따라 추가 확인 없이 주문을 보냅니다.'
                if not confirm(self.env.text()+' 확인','\n'.join(report)+'\n\n'+msg+'\n손절·시간 종료 시장가 · 지정가 미체결 및 시장가 체결 오차 가능.\n다른 봇과 수동 주문이 없는 전용 계좌에서만 사용하세요.'):return
                if self.mode=='live' and QInputDialog.getText(self,'실거래 주문 승인','실제 자금이 사용됩니다. LIVE를 입력하세요.')!=('LIVE',True):return
        self.worker.send(cmd,ids)
    def edit(self,kind):
        if not self.ok:warn('계좌 연결 후 이용하거나 모의매매로 실행하세요.');return
        b=self.current();original=selected(self.table)
        if kind!='new' and not b:return
        if kind=='edit' and active(b):warn('정지하고 포지션이 종료된 후 수정하세요.');return
        c=template() if kind=='new' else copy.deepcopy(b['c'])
        if kind=='clone':c['name']+=' 복사'
        d=Edit(c)
        if d.exec():self.worker.send('new',d.c,original if kind=='edit' else None);self.showPage(1)
    def quote(self):
        b=self.current()
        if not b:return
        c=b['c'];d=QDialog(self);d.setWindowTitle(title(b)+' · Gate 봉차트');d.resize(990,680)
        a=card(QVBoxLayout(d),1)
        ch=Market(self.mode);ch.select(b);ch.data=self.spark.data;ch.asof=self.spark.asof;ch.failed=self.spark.failed;a.addWidget(ch,3)
        a.addWidget(info('봉 시작 시각 KST  ·  차트는 진행 봉 포함  ·  아래는 창을 열 때 봇이 마지막으로 계산한 값'))
        tab=grid();a.addWidget(tab,1);fill(tab,['지표','계산값'],[[m,val] for m,val in zip(['CRSI (3,2,100)'] if is_crsi(c) else metrics,b.get('values',[]))],sort=False)
        d.exec();d.deleteLater()
    def fromTest(self):
        if not self.ok:warn('계좌 연결이 필요합니다.');return
        d=Edit(copy.deepcopy(self.test.config))
        if d.exec():self.worker.send('new',d.c,None);self.showPage(1)
    def tryBot(self):
        if self.current() and self.test.go.isEnabled():self.test.setc(self.current()['c']);self.showPage(6)
    def statsBot(self):
        i=selected(self.table)
        if i:self.showPage(2);self.report.bot.setCurrentIndex(self.report.bot.findData(i))
    @Slot(object)
    def receive(self,event):
        if event[0]=='mobile':self.mobileText.setText(event[1]);self.updatePermission();return
        if event[0]=='permission':
            self.updatePermission();self.mobileText.setText('모바일 재개 허용됨' if event[1] else '모바일 재개 해제됨 · 실행 중인 봇 유지');return
        if event[0]=='request':
            c=event[1];b=self.bots.get(c['bot']);relay=self.worker.relay
            if self.closing or not b or not relay.rec or not mobile.valid_cmd(c,relay.session,now()):return
            x=b['c'];msg=f"{self.env.text()} · {title(b)} · {x['coin']} {x['tf']}  {x['lev']}배  {x['cap']:g} USDT\n휴대폰에서 요청한 감시를 시작할까요? 신규 주문이 발생할 수 있습니다."
            yes=confirm('휴대폰 시작 요청',msg)
            if yes and self.mode=='live':yes=QInputDialog.getText(self,'실거래 확인','실제 자금이 사용됩니다. LIVE를 입력하세요.')==('LIVE',True)
            if yes:self.worker.send('remote',c,True)
            else:relay.ack(c,'PC에서 거절')
            return
        if event[0]=='ready':self.doUpdate(event[1]);return
        if event[0]=='synced':QMessageBox.information(self,'보유 기록 확인',event[1]);return
        if event[0]=='diag':
            if len(event)>3 and event[3] and self.retryLeft and '403' in event[1]:
                self.retryTimer.start(60000);self.bottom.setText('403 지속 · 1분 뒤 조회 재확인 · 남은 횟수 '+str(self.retryLeft));return
            self.retryLeft=0
            msg=QMessageBox(QMessageBox.Information,'계좌 진단 · 주문 없음',event[1],parent=self)
            msg.setTextFormat(Qt.PlainText);msg.setTextInteractionFlags(Qt.TextSelectableByMouse)
            retry=None
            if len(event)>2 and '403' in event[1] and not any(active(b) for b in self.bots.values()):
                retry=msg.addButton('1분마다 5회 재진단',QMessageBox.ActionRole)
                msg.addButton(QMessageBox.Close)
            msg.exec()
            if retry and msg.clickedButton()==retry:
                self.retryContract=event[2];self.retryLeft=5;self.retryTimer.start(60000)
                self.bottom.setText('1분 뒤 조회 재확인 · 자동 주문 없음')
            self.refresh();return
        if event[0]=='transferFailed':
            self.closing=False
            self.setEnabled(True)
            warn('인계 미확정 · 기기 연결 및 Gate 주문을 확인하세요. 설정에서 연결 상태를 확인하세요.')
            self.refresh()
            return
        if event[0]=='quitBlocked':
            self.closing=False;self.setEnabled(True)
            warn('2차 예약 확인 필요 · 봇을 중지하고 Gate에서 주문 취소를 확인하세요.');return
        if event[0]=='quit':self.done=True;self.close();return
        if event[0]=='error':self.bottom.setText(event[1]);warn(event[1]);return
        old=(self.ok,self.data.get('daily'),self.data.get('lossMode'))
        _,self.data,self.total,self.ok=event;self.bots=self.data['bots']
        if old!=(self.ok,self.data.get('daily'),self.data.get('lossMode')):self.syncDaily()
        self.refresh()
    def refresh(self):
        self.probe.setEnabled(self.ok);self.login.setEnabled(not self.ok);self.login.setText('연결됨' if self.ok else '계좌 연결')
        peer=self.worker.desktop
        self.switchLink.setEnabled(self.ok and self.mode!='paper' and not (peer and peer.ready))
        if peer:
            self.peerStatus.setText(('PC 주문 담당 · 갤럭시 대기' if time.monotonic()-peer.last<20 else '연결 지연 · 신규 중지') if peer.ready else '인계 대기 · 다시 연결하세요')
        bs={i:b for i,b in self.bots.items() if not b['archive']};watch=sum(bool(b.get('run')) for b in bs.values())
        self.balance.setText((f'최근 잔고 {self.total:,.2f}  ·  ' if self.total is not None else '')+f'감시 {watch} / {len(bs)}    미실현 {sum(unreal(b) for b in bs.values()):+.4f}')
        if any(b.get('closePending') or (holding(b) and delayed(b,self.ok)) for b in bs.values()):self.balance.setText(self.balance.text().split('미실현')[0]+'미실현 확인 필요')
        if peer:
            if not peer.ready:self.balance.setText('인계 미확정 · Gate 확인')
            elif time.monotonic()-peer.last>20:self.balance.setText('갤럭시 연결 지연 · 신규 중지')
        self.bottom.setText(('보유분 관리 꺼짐 · 내 봇에서 관리를 재개하세요' if any(active(b) and not b.get('watch') for b in bs.values()) else self.data['log'][0] if self.data['log'] else '모의매매  ·  실제 주문이 전송되지 않습니다.' if self.mode=='paper' else '계좌를 연결하세요. 시작 전까지 주문은 꺼져 있습니다.')[:95])
        self.lossDetail.setText(loss_status(self.data) if self.ok else '연결 후 확인할 수 있습니다.')
        if self.i==1 and self.ok and any(active(b) for b in bs.values()):
            self.lossBar.setText(loss_status(self.data).replace('\n',' · '))
            self.lossBar.show()
        else:self.lossBar.hide()
        self.updatePermission()
        extra=closed.extras(self.data)
        sync=self.data.get('closedError') or ('최근 조회 '+stamp(self.data['closedAt'],'%m/%d %H:%M') if self.data.get('closedAt') else '계좌 내역 대기' if self.mode!='paper' else '모의')
        if self.i==2:self.report.account(self.data,extra)
        if self.i in (2,3,4,5):self.report.setup(self.bots,self.i,extra,sync);return
        if self.i>1:return
        rows=[];home=[]
        for i,b in bs.items():
            c=b['c'];group=b.get('group') or i
            members=[v for k,v in self.bots.items() if (v.get('group') or k)==group]
            hist=[r for v in members for r in v['hist']]
            tod=sum(r['net'] for r in hist if day(r['end'])==day(now()));roi=round(sum(r['net'] for r in hist)/c['cap']*100,4)
            home.append([title(b),c['coin'],status(b),round(tod,5),roi,len(hist),b['note']])
            pos=holding(b);old=delayed(b,self.ok)
            qty=marketprice(pos.get('remain',pos['qty'])) if pos else '—'
            pnl=(('최근 ' if old else '')+f'{unreal(b):+,.4f}') if pos else '—'
            rows.append([title(b),c['coin'],status(b),qty,pnl,c['tf'],str(c['lev'])+'×',round(b['rsi'],2) if 'rsi' in b else '—',roi,closed.rate(hist),len(hist),c['cap'],b.get('px','—')])
        ids=list(bs)
        if self.i==1:
            w=self.table;scrollX=w.horizontalScrollBar().value();w.blockSignals(True)
            fill(w,['봇','종목','상태','잔량','미실현 USDT','봉','배율','RSI/CRSI','누적 %','승률','종료','기준액','현재가'],rows,ids,(8,),False)
            h=w.horizontalHeader();h.setMinimumSectionSize(46);h.setSectionResizeMode(QHeaderView.ResizeToContents);h.setStretchLastSection(True)
            for idx,b in enumerate(bs.values()):
                if not holding(b):continue
                item=w.item(idx,4);item.setForeground(QColor(ui.warn if delayed(b,self.ok) else ui.accent if unreal(b)>0 else ui.fg if not unreal(b) else '#ed576e'))
                for j in [3,4]:
                    it=w.item(idx,j);f=it.font();f.setBold(True);it.setFont(f)
                    it.setToolTip(('마지막 기록 · ' if delayed(b,self.ok) else '')+it.text()+(' '+b['c']['coin'] if j==3 else ' USDT · 표시가 기준, 비용 제외'))
            w.horizontalScrollBar().setValue(scrollX);w.blockSignals(False);self.detail()
            self.logs.setPlainText('\n'.join(self.data['log']));return
        tr,cap=totals([b for b in self.bots.values() if not b['archive'] or b['hist']]);kpis(self.kt,tr,cap)
        days=[0,7,30][self.periodHome.currentIndex()]
        shown=[r for r in tr if not days or r['end']>=now()-86400*days]
        plot(self.chart,shown)
        net=sum(r['net'] for r in shown)
        self.homeSum.setText(f'{net:+,.4f} USDT' if shown else '— USDT')
        style(self.homeSum,24,tone(net))
        buckets=defaultdict(float)
        for b in bs.values():buckets[b['c']['coin']]+=b['c']['cap']
        self.allocation.values=buckets;self.allocation.update()
        self.kt[3].setText(closed.rate(tr+extra));self.kt[4].setText(str(len(tr)+len(extra)))
        self.rates.setText(f'봇 {closed.rate(tr)} ({len(tr)}건)  ·  수동·기타 {closed.rate(extra)} ({len(extra)}건)  ·  최초 30일 이후 누적  ·  {sync}')
        self.homeNote.setText(f"오늘 {sum(r['net'] for r in tr if day(r['end'])==day(now())):+.5f} USDT   ·   선택 기간 종료 {len(shown)}건")
        self.empty.setVisible(not bs);self.homeTable.setVisible(bool(bs))
        fill(self.homeTable,['봇','종목','상태','오늘 USDT','누적 %','거래','최근 활동'],home,ids,(3,4),False)
    def closeEvent(self,e):
        if self.done:e.accept();return
        e.ignore()
        if self.closing:return
        if self.worker.desktop and self.worker.desktop.ready:
            if not confirm('갤럭시로 인계','실행 중인 봇과 보유분 관리를 갤럭시에 넘기고 PC 앱을 닫을까요?'):return
        elif any(active(b) for b in self.bots.values()) and not confirm('종료 확인','포지션은 그대로 남습니다. 추적·시간 종료 및 보호 주문 감시도 중단됩니다. 앱을 닫을까요?'):return
        self.closing=True;self.setEnabled(False);self.worker.send('quit')
def main():
    app=QApplication(sys.argv);app.setStyle('Fusion');ui.apply(ui.dark);app.setFont(QFont('Malgun Gothic'));app.setWindowIcon(QIcon('icon.ico'))
    HOME.mkdir(parents=True,exist_ok=True);lock=QLockFile(str(HOME/'pro.lock'))
    if not lock.tryLock(0):warn('단단 PRO가 이미 실행 중입니다.');return
    sock=socket.socket()
    try:
        if os.name=='nt':sock.setsockopt(socket.SOL_SOCKET,socket.SO_EXCLUSIVEADDRUSE,1)
        sock.bind(('127.0.0.1',49732))
    except OSError:warn('기존 단단 앱을 종료하고 다시 시도하세요.');return
    if os.name=='nt' and '--testnet' not in sys.argv:
        status=updates.shortcut_status(ROOT,updates.VERSION)
        if status.startswith('바로가기 실패'):warn(status+' · 앱은 계속 실행됩니다.')
    if '--testnet' in sys.argv:mode='testnet'
    else:
        p=QDialog();p.setWindowTitle('단단 PRO');l=QVBoxLayout(p);l.setContentsMargins(28,26,28,26);l.setSpacing(15)
        l.addWidget(label('단단 PRO',28,BLUE,True));l.addWidget(label('어떤 환경에서 시작할까요?',18,INK,True))
        l.addWidget(info('모의매매는 키가 필요 없습니다. 환경마다 봇과 통계를 따로 저장합니다.'))
        l.addWidget(button('모의매매  ·  백테스트',p.accept,'primary'));l.addWidget(button('Gate 실거래 계좌',lambda:p.done(2)))
        l.addWidget(info('앱을 열어도 자동으로 거래를 시작하지 않습니다.'))
        r=p.exec()
        if not r:return
        mode='paper' if r==1 else 'live'
    win=Desk(mode);win.show();app.exec();lock.unlock()
if __name__=='__main__':
    try:main()
    except Exception as e:
        if os.name=='nt':ctypes.windll.user32.MessageBoxW(0,'Dandan PRO  '+str(e)[:240],'Dandan',16)
        raise
