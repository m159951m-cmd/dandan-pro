"""Desktop palette, navigation glyphs and allocation view."""
from PySide6.QtWidgets import QWidget,QApplication,QLabel
from PySide6.QtCore import Qt,QRectF,QPointF,QSettings
from PySide6.QtGui import QPainter,QColor,QPen,QPixmap,QIcon,QPalette,QFont
settings=QSettings('DandanPRO','Desktop')
dark=settings.value('night',True,type=bool)
def colors(night):
    global dark,bg,surface,sub,line,fg,muted,accent,tint,on,up,down,warn,alert
    dark=night
    bg,surface,sub,line,fg,muted,accent,tint,on,up,down,warn,alert=(
    ('#0b1018','#141c28','#1d2838','#263345','#eef5ff','#a0b0c6','#57e2c0','#163a38','#08241f','#ff858f','#80afff','#ffc570','#45252f')
    if night else
    ('#f2f5f9','#ffffff','#f1f5fa','#e2e8f0','#152338','#62738a','#087c69','#ddf7f0','#ffffff','#d64558','#2369d4','#a66000','#ffe9ed'))
colors(dark)
def color(c):
    return {'#192432':fg,'#64748a':muted,'#2576f8':down,'#ea4e5b':up,'#00866d':accent}.get(c,c)
def sheet():
    return f"""
    QWidget {{color:{fg};font-size:14px;selection-background-color:{tint};selection-color:{fg}}}
    QWidget#main,QDialog,QScrollArea,QScrollArea>QWidget>QWidget {{background:{bg};border:none}}
    QWidget#rail {{background:{surface};border-right:1px solid {line}}}
    QFrame#card {{background:{surface};border:1px solid {line};border-radius:16px}}
    QPushButton {{background:{sub};color:{fg};border:none;border-radius:9px;padding:9px 13px;font-weight:600}}
    QPushButton:hover,QPushButton:checked {{background:{tint};color:{accent}}}
    QPushButton:pressed {{background:{line}}}
    QPushButton[nav="true"] {{background:transparent;text-align:left;font-size:14px;padding:12px;color:{muted}}}
    QPushButton[nav="true"]:checked,QPushButton[nav="true"]:hover {{color:{accent};background:{tint}}}
    QPushButton#primary {{background:{accent};color:{on};font-weight:700;padding:12px 17px;font-size:15px}}
    QPushButton#primary:hover {{background:{down};color:{on}}}
    QPushButton#stop {{background:{alert};color:{up};padding:11px 14px}}
    QPushButton:disabled,QPushButton#primary:disabled {{background:{sub};color:{muted}}}
    QLineEdit,QComboBox,QDateEdit,QDateTimeEdit,QDoubleSpinBox,QSpinBox {{padding:7px 8px;background:{sub};border:1px solid {line};border-radius:7px;min-height:19px}}
    QLineEdit:focus,QComboBox:focus,QSpinBox:focus,QDoubleSpinBox:focus {{border-color:{accent}}}
    QAbstractItemView,QPlainTextEdit {{background:{surface};color:{fg};border:none;outline:none}}
    QPlainTextEdit {{font-size:13px;color:{muted}}}
    QTableWidget {{background:{surface};border:0;gridline-color:{line}}}
    QTableWidget::item {{border-bottom:1px solid {line};padding:3px 5px}}
    QTableWidget::item:selected {{background:{tint}}}
    QHeaderView,QHeaderView::section,QTableCornerButton::section {{background:{sub};padding:7px 3px;border:none;color:{muted};font-size:13px}}
    QHeaderView {{padding:0}}
    QTabWidget::pane {{border:0;background:{surface}}}
    QTabBar::tab {{padding:10px 13px;background:{sub};color:{muted}}}
    QTabBar::tab:selected {{color:{accent};background:{surface};font-weight:bold}}
    QCheckBox {{spacing:8px}} QCheckBox::indicator {{width:17px;height:17px}}
    QScrollBar:vertical {{background:transparent;width:9px}} QScrollBar:horizontal {{background:transparent;height:9px}}
    QScrollBar::handle {{background:{line};border-radius:4px;min-height:20px;min-width:20px}}
    QScrollBar::add-line,QScrollBar::sub-line {{width:0;height:0}}
    QToolTip {{background:{surface};color:{fg};border:1px solid {line};padding:6px}}
    QLabel#detail {{background:{sub};border-radius:10px;padding:12px}}
    """
def apply(night):
    colors(night)
    app=QApplication.instance();p=app.palette()
    for role,c in [(QPalette.Window,bg),(QPalette.Base,surface),(QPalette.Button,sub),(QPalette.Text,fg),(QPalette.ButtonText,fg),(QPalette.WindowText,fg),(QPalette.Highlight,tint),(QPalette.HighlightedText,fg),(QPalette.PlaceholderText,muted)]:
        p.setColor(role,QColor(c))
    app.setPalette(p);app.setStyleSheet(sheet())
    for w in app.allWidgets():
        if hasattr(w,'fontSpec'):font(w,*w.fontSpec)
def font(w,n,c,b):
    w.fontSpec=(n,c,b)
    w.setStyleSheet('font-size:%dpx;color:%s;font-weight:%s;'%(n,color(c),'700' if b else '400'))
def icon(i,active=False):
    pix=QPixmap(48,48);pix.fill(Qt.transparent)
    p=QPainter(pix);p.scale(2,2);p.setRenderHint(QPainter.Antialiasing)
    p.setPen(QPen(QColor(accent if active else muted),1.75,Qt.SolidLine,Qt.RoundCap,Qt.RoundJoin))
    def box(x,y,w,h,r=2):p.drawRoundedRect(QRectF(x,y,w,h),r,r)
    def line(*args):p.drawPolyline([QPointF(*t) for t in zip(args[::2],args[1::2])])
    if i==0:
        for x in (3,14):
            for y in (3,14):box(x,y,7,7)
    elif i==1:
        box(3,7,18,13,4);line(12,3,12,7);line(9,12,9,14);line(15,12,15,14)
    elif i==2:
        for x,h in [(4,7),(11,16),(18,11)]:box(x,21-h,3,h,1)
    elif i==3:
        line(6,4,18,4,18,10,16,14,12,16,8,14,6,10,6,4);line(6,6,2,6,3,10,7,12);line(18,6,22,6,21,10,17,12);line(12,16,12,21);line(8,21,16,21)
    elif i==4:
        box(3,5,18,16);line(3,10,21,10);line(8,3,8,7);line(16,3,16,7);line(8,15,10,15)
    elif i==5:line(3,8,20,8,16,4);line(21,16,4,16,8,20)
    elif i==6:line(3,4,3,20,21,20);line(6,15,11,10,14,13,21,5)
    else:
        for y,x in [(6,8),(12,16),(18,10)]:
            line(3,y,x-2,y);line(x+2,y,21,y);p.drawEllipse(QPointF(x,y),2,2)
    p.end();return QIcon(pix)
class Allocation(QWidget):
    def __init__(self):
        super().__init__();self.setMinimumSize(250,154);self.values={}
    def paintEvent(self,event):
        p=QPainter(self);p.setRenderHint(QPainter.Antialiasing)
        a=sorted(self.values.items(),key=lambda v:-v[1]);total=sum(self.values.values())
        if len(a)>4:a=a[:3]+[('기타',sum(v for k,v in a[3:]))]
        size=min(self.height()-30,self.width()*.43,156);cy=self.height()/2
        rect=QRectF(11,cy-size/2,size,size)
        p.setPen(QPen(QColor(line),12));p.drawEllipse(rect)
        angle=90
        for i,(name,v) in enumerate(a):
            c=QColor([accent,'#739cff','#aa89fa','#f0a64c'][i])
            span=v/total*360
            p.setPen(QPen(c,12));p.drawArc(rect,int(angle*16),-round(max(.2,span-(3 if len(a)>1 else 0))*16));angle-=span
            y=cy+(i-(len(a)-1)/2)*30;x=size+35
            p.setPen(Qt.NoPen);p.setBrush(c);p.drawEllipse(QPointF(x,y),4,4)
            p.setPen(QColor(fg));p.drawText(QRectF(x+10,y-11,self.width()-x-10,22),Qt.AlignVCenter|Qt.AlignLeft,p.fontMetrics().elidedText(name,Qt.ElideRight,int(self.width()-x-64)))
            p.setPen(QColor(muted));p.drawText(QRectF(x,y-11,self.width()-x,22),Qt.AlignVCenter|Qt.AlignRight,f'{v/total:.0%}')
        p.setPen(QColor(fg));p.drawText(rect,Qt.AlignCenter,f'{total:,.0f}\nUSDT' if total else '—')
        if not a:p.setPen(QColor(muted));p.drawText(QRectF(size+34,0,self.width()-size-34,self.height()),Qt.AlignCenter,'등록된 봇 없음')
        p.end()
class Trend(QWidget):
    def __init__(self):
        super().__init__();self.values=[];self.setMinimumSize(120,46);self.setMaximumHeight(56)
    def paintEvent(self,event):
        if len(self.values)<2:return
        p=QPainter(self);p.setRenderHint(QPainter.Antialiasing)
        lo=min(self.values);hi=max(self.values);span=hi-lo
        pts=[QPointF(5+i*(self.width()-10)/(len(self.values)-1),5+(self.height()-10)*((hi-y)/span if span else .5)) for i,y in enumerate(self.values)]
        c=QColor(accent if self.values[-1]>=self.values[0] else down)
        p.setPen(QPen(c,1.8));p.drawPolyline(pts);p.setBrush(c);p.drawEllipse(pts[-1],2.4,2.4);p.end()
