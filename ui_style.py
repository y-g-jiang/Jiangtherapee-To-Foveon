"""Shared Qt style and vector graphics for the local RAW editor."""
from PySide6.QtCore import Qt,QSize,QRectF,QPointF,QEvent,QByteArray
from PySide6.QtGui import QColor,QPainter,QPen,QFont,QFontDatabase,QIcon,QPixmap,QImage,QPalette
from PySide6.QtWidgets import (QApplication,QLabel,QPushButton,QHBoxLayout,QVBoxLayout,QFrame,
 QComboBox,QSlider,QSizePolicy,QWidget,QDoubleSpinBox,QStyleOptionSlider,QStyle,QToolButton,QAbstractSpinBox)
from PySide6.QtSvg import QSvgRenderer
from functools import lru_cache
from pathlib import Path
INK='#f1f0ec';SUB='#afaead';FAINT='#929497';ORANGE='#ff865e';LINE='#393b3e'
BASE='#202123';DARK='#141516';PANEL='#242527';RECESS='#191a1c'
ROOT=Path(__file__).resolve().parent
ICONS={
'folder':'<path d="M3 19.5V5.8A1.8 1.8 0 0 1 4.8 4H10l2 2.7h7a2 2 0 0 1 2 2V10M3 19.5l2.2-8.1A2 2 0 0 1 7 10h15l-2.5 8a2 2 0 0 1-2 1.5H3Z"/>',
'upload':'<path d="M12 16V3m-5 5 5-5 5 5M4 14v5a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-5"/>',
'export':'<path d="M12 3v12m-5-5 5 5 5-5M4 15v4a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-4"/>',
'undo':'<path d="m9 5-6 6 6 6M3 11h10q7 0 7 8"/>',
'redo':'<path d="m15 5 6 6-6 6M21 11H11q-7 0-7 8"/>',
'reset':'<path d="M4 4v6h6M4.5 10A8.5 8.5 0 1 1 5 16"/>',
'photo':'<rect x="3" y="4" width="18" height="16" rx="2.2"/><path d="m4 18 5-5 3 3 4-5 4 5"/><circle cx="9" cy="9" r="1.6"/>',
'single':'<rect x="2.5" y="4" width="19" height="16" rx="2"/>',
'split':'<path d="M12 2v20M9 5H4a1 1 0 0 0-1 1v12a1 1 0 0 0 1 1h5M15 5h5a1 1 0 0 1 1 1v12a1 1 0 0 1-1 1h-5"/><path fill="currentColor" stroke="none" d="M14.6 5h6v14h-6z" opacity=".5"/>',
'dual':'<rect x="2" y="4.5" width="8" height="15" rx="1.2"/><rect x="14" y="4.5" width="8" height="15" rx="1.2"/>',
'fit':'<path d="M3 9V4h5m8 0h5v5M3 15v5h5m8 0h5v-5"/><rect x="7" y="8" width="10" height="8" rx="1"/>',
'minus':'<path d="M5 12h14"/>',
'plus':'<path d="M5 12h14M12 5v14"/>',
'down':'<path d="m6 9 6 6 6-6"/>',
'right':'<path d="m9 6 6 6-6 6"/>',
'pin':'<path d="M7 3h10l-1.5 7 3 3v1H5.5v-1l3-3L7 3ZM12 14v7"/>',
'cross':'<circle cx="12" cy="12" r="7.4"/><path d="M12 1v6M12 17v6M1 12h6M17 12h6"/><circle cx="12" cy="12" r="1"/>',
'contrast':'<circle cx="12" cy="12" r="8.6"/><path fill="currentColor" d="M12 3.5a8.5 8.5 0 0 1 0 17z"/>',
'edit':'<path d="M2.5 6.5H9m4 0h8.5M2.5 17.5h10m4 0h5"/><circle cx="10" cy="6.5" r="2.5"/><circle cx="15.5" cy="17.5" r="2.5"/>',
'camera':'<path d="M4.5 7H8l1.7-3h4.6L16 7h3.5A2.5 2.5 0 0 1 22 9.5v8a2.5 2.5 0 0 1-2.5 2.5h-15A2.5 2.5 0 0 1 2 17.5v-8A2.5 2.5 0 0 1 4.5 7Z"/><circle cx="12" cy="13" r="4"/>',
'chart':'<path d="M3 3v17h18M7 16v-4m4 4V6m4 10V9m4 7v-5"/>',
'chip':'<rect x="5" y="5" width="14" height="14" rx="2"/><rect x="9" y="9" width="6" height="6"/><path d="M9 2v3m6-3v3M9 19v3m6-3v3M2 9h3m-3 6h3m14-6h3m-3 6h3"/>',
'more':'<circle cx="5" cy="12" r="1"/><circle cx="12" cy="12" r="1"/><circle cx="19" cy="12" r="1"/>',
'close':'<path d="M6 6l12 12M6 18 18 6"/>',
'check':'<path d="m4 12 5 5 11-11"/>',
'keys':'<rect x="2" y="5" width="20" height="14" rx="2"/><path d="M6 9h.1M10 9h.1m3.9 0h.1M18 9h.1M6 12h.1M10 12h.1m3.9 0h.1M18 12h.1M9 15h6"/>',
'file':'<path d="M14 3H6a1 1 0 0 0-1 1v16a1 1 0 0 0 1 1h12a1 1 0 0 0 1-1V8l-5-5ZM14 3v6h5M8.5 13h7m-7 4h5"/>',
'layers':'<path d="m2 7 10-5 10 5-10 5L2 7Zm0 5 10 5 10-5M2 17l10 5 10-5"/>',
'brand':'<path fill="#aa4635" stroke="none" d="m1 16 11 5.2L23 16v3L12 24 1 19z"/><path fill="#f26a47" stroke="none" d="m1 10.7 11 5.1 11-5.1v3.2L12 19 1 13.9z"/><path fill="#ff9969" stroke="none" d="m1 5.5 11-5.3 11 5.3v3L12 13.7 1 8.5z"/><path fill="#ff784d" stroke="none" d="m1 5.5 11 5.2L23 5.5v3L12 13.7 1 8.5z"/>'
}
def draw_icon(p,rect,name,ink=INK):
    body=ICONS[name].replace('currentColor',ink)
    source=f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="{ink}" stroke-width="1.65" stroke-linecap="round" stroke-linejoin="round">{body}</svg>'
    QSvgRenderer(QByteArray(source.encode())).render(p,QRectF(rect))
@lru_cache(220)
def icon(name,ink=INK,n=18):
    pix=QPixmap(n*3,n*3);pix.fill(Qt.transparent)
    p=QPainter(pix);p.setRenderHint(QPainter.Antialiasing);draw_icon(p,pix.rect(),name,ink);p.end()
    pix.setDevicePixelRatio(3)
    return QIcon(pix)
def font(px=13,bold=False,family='Microsoft YaHei UI'):
    f=QFont(family);f.setPixelSize(px)
    if bold:f.setWeight(QFont.DemiBold)
    return f
def box(vertical=False,margin=(0,0,0,0),gap=0,parent=None):
    q=QVBoxLayout(parent) if vertical else QHBoxLayout(parent)
    q.setContentsMargins(*margin);q.setSpacing(gap);return q
def lab(text,role='',tip=''):
    w=QLabel(text);w.setTextFormat(Qt.PlainText);w.setObjectName(role)
    if tip:w.setToolTip(tip)
    return w
def pic(name,size=18,tint=SUB):
    w=QLabel();w.setFixedSize(size,size);w.setPixmap(icon(name,tint,size).pixmap(QSize(size,size),2.))
    w.setAlignment(Qt.AlignCenter);w.setScaledContents(True);return w
def bar(vertical=True,h=22):
    v=QFrame();v.setObjectName('rule')
    if vertical:v.setFixedSize(1,h)
    else:v.setFixedHeight(1)
    return v
def btn(text='',sym='',tip='',role='ghost',dim=17,fn=None):
    q=QPushButton(text);q.setObjectName(role);q.setCursor(Qt.PointingHandCursor)
    if sym:
        q.setIcon(icon(sym,'#231b19' if role=='primary' else (INK if text else '#c0c0c1'),dim));q.setIconSize(QSize(dim,dim))
    if tip:q.setToolTip(tip);q.setAccessibleName(tip)
    if not text:q.setFixedSize(31,31)
    if fn:q.clicked.connect(lambda *_:fn())
    return q
class Select(QComboBox):
    def __init__(self,items=None):
        super().__init__();self.setCursor(Qt.PointingHandCursor);self.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.setMinimumContentsLength(2);self.setSizePolicy(QSizePolicy.Expanding,QSizePolicy.Fixed)
        self.setFixedHeight(33)
        if items:
            for i,n in items.items():self.addItem(n,i)
    def choose(self,key):
        previous=self.blockSignals(True);self.setCurrentIndex(self.findData(key));self.blockSignals(previous)
    def wheelEvent(self,e):e.ignore()
    def paintEvent(self,e):
        super().paintEvent(e)
        p=QPainter(self);draw_icon(p,QRectF(self.width()-25,self.height()/2-7,14,14),'down',SUB);p.end()
class Slider(QSlider):
    def __init__(self,minimum,maximum,reset,offset=0):
        super().__init__(Qt.Horizontal);self.setRange(minimum,maximum)
        self.reset=reset;self.start=offset;self.setCursor(Qt.PointingHandCursor)
        self.setFixedHeight(18);self.setFocusPolicy(Qt.StrongFocus)
    def wheelEvent(self,e):e.ignore()
    def mouseDoubleClickEvent(self,e):self.reset()
    def jump(self,e):self.setValue(round(self.minimum()+(self.maximum()-self.minimum())*(e.position().x()-6)/max(1,self.width()-12)))
    def mousePressEvent(self,e):
        if e.button()==Qt.LeftButton:self.setSliderDown(True);self.jump(e)
        elif e.button()==Qt.RightButton:self.reset()
    def mouseMoveEvent(self,e):
        if self.isSliderDown():self.jump(e)
    def mouseReleaseEvent(self,e):
        if self.isSliderDown():self.jump(e);self.setSliderDown(False)
    def paintEvent(self,event):
        p=QPainter(self);p.setRenderHint(QPainter.Antialiasing)
        pos=lambda t:6+(self.width()-12)*(t-self.minimum())/max(1,self.maximum()-self.minimum())
        y=self.height()/2;x=pos(self.value());t=pos(max(self.minimum(),min(self.maximum(),self.start)))
        p.setPen(QPen(QColor('#525458'),3,Qt.SolidLine,Qt.RoundCap));p.drawLine(QPointF(6,y),QPointF(self.width()-6,y))
        if self.minimum()<self.start<self.maximum():
            p.setPen(QColor('#838588'));p.drawLine(QPointF(t,y-4),QPointF(t,y+4))
        p.setPen(QPen(QColor(ORANGE if self.isEnabled() else FAINT),3,Qt.SolidLine,Qt.RoundCap));p.drawLine(QPointF(t,y),QPointF(x,y))
        p.setPen(QPen(QColor('#161719'),1));p.setBrush(QColor(ORANGE if self.underMouse() or self.hasFocus() else INK));p.drawEllipse(QPointF(x,y),5.6,5.6)
        p.end()
class Number(QDoubleSpinBox):
    def __init__(self,lo,hi,step,decimals):
        super().__init__()
        self.setButtonSymbols(QAbstractSpinBox.NoButtons);self.setDecimals(decimals);self.setRange(lo,hi);self.setSingleStep(step)
        self.setKeyboardTracking(False);self.setAlignment(Qt.AlignRight);self.setFixedSize(66,24);self.setFocusPolicy(Qt.StrongFocus)
    def wheelEvent(self,e):
        if self.hasFocus():super().wheelEvent(e)
        else:e.ignore()
    def focusInEvent(self,e):super().focusInEvent(e);self.selectAll()
STYLE="""
QWidget {color:#e6e6e6;font-family:'Microsoft YaHei UI';font-size:13px;}
QMainWindow,QDialog {background:#202123;}
QLabel {background:transparent;}
QLabel#title {font-family:'Segoe UI';font-size:19px;font-weight:600;color:#fcfbf8;}
QLabel#subtitle {font-family:'Segoe UI';font-size:18px;color:#b7b7b8;}
QLabel#strong {font-weight:600;font-size:14px;color:#f1f0ec;}
QLabel#headline {font-weight:600;font-size:21px;color:#f1f0ec;}
QLabel#secondary {color:#b2b3b5;font-size:12px;}
QLabel#muted {color:#a0a2a5;font-size:12px;}
QLabel#hint {font-size:12px;color:#ff986f;}
QLabel#value {font:13px 'Segoe UI';color:#e1e0df;}
QFrame#top {background:#242527;border-bottom:1px solid #393a3d;}
QFrame#panel {background:#242527;border-left:1px solid #3a3b3d;}
QFrame#rule {background:#3a3b3e;border:none;}
QFrame#tools {background:#1c1d1f;}
QFrame#foot {background:#1d1e20;border-top:1px solid #37383a;}
QFrame#film {background:#202123;border-top:1px solid #37383a;}
QFrame#segment {border-radius:6px;background:#121315;border:1px solid #333538;}
QPushButton {background:transparent;border:1px solid transparent;border-radius:6px;padding:0 9px;min-height:29px;}
QPushButton:hover {background:#38393c;color:white;}
QPushButton:pressed {background:#161719;}
QPushButton:disabled {color:#74767b;}
QPushButton:focus-visible {border:1px solid #b1654d;}
QPushButton:checked {background:#414245;color:white;}
QPushButton#plain {background:#303134;border:1px solid #48494e;min-height:32px;padding:0 13px;}
QPushButton#plain:hover {background:#404144;border-color:#595b60;}
QPushButton#primary {background:#ff885e;color:#211b18;font-weight:600;border:0;min-height:36px;padding:0 18px;}
QPushButton#primary:hover {background:#ffa37e;}
QPushButton#primary:pressed {background:#ef724a;}
QPushButton#primary:disabled {background:#523e37;color:#a99891;}
QPushButton#segment {min-height:26px;color:#bfc0c3;padding:0 10px;border:0;border-radius:4px;font-size:12px;}
QPushButton#segment:checked {background:#434449;color:#fff;}
QPushButton#segment:hover:!checked {background:#292a2d;}
QPushButton#tab {color:#b7b8bc;border:0;border-bottom:2px solid transparent;border-radius:0;padding:0 2px;min-height:36px;}
QPushButton#tab:checked {background:transparent;color:#ff996d;font-weight:600;border-bottom:2px solid #ff865e;}
QPushButton#tab:hover {color:#ffe1cc;}
QPushButton#small {font-size:12px;padding:0 5px;min-height:24px;color:#bfc0c2;}
QPushButton#link {font-size:12px;padding:0 6px;min-height:24px;color:#ff9d77;}
QComboBox,QLineEdit,QDoubleSpinBox {border:1px solid #414347;border-radius:5px;background:#1b1c1e;color:#f4f3ef;padding:0 8px;selection-background-color:#a9492c;}
QComboBox:hover,QLineEdit:hover,QDoubleSpinBox:hover {border-color:#67696d;}
QComboBox:focus,QLineEdit:focus,QDoubleSpinBox:focus {border-color:#ee825b;}
QComboBox:disabled,QLineEdit:disabled,QDoubleSpinBox:disabled {color:#85878a;}
QComboBox::drop-down {border:none;width:27px;}
QComboBox::down-arrow {image:none;}
QComboBox QAbstractItemView,QMenu {background:#2c2d30;color:#f0efed;border:1px solid #494b4e;outline:none;selection-background-color:#494a4d;padding:5px;}
QComboBox QAbstractItemView::item {min-height:28px;padding:4px;}
QMenu::item {padding:7px 22px 7px 16px;border-radius:4px;}
QMenu::item:selected {background:#48494c;}
QMenu::separator {height:1px;background:#484a4c;margin:5px 8px;}
QDoubleSpinBox {background:#1d1e20;border:1px solid #37393b;padding:0 5px;font:13px 'Segoe UI';border-radius:4px;}
QScrollArea,QScrollArea > QWidget > QWidget {background:transparent;border:none;}
QScrollBar:vertical {background:transparent;width:7px;border:0;}
QScrollBar::handle:vertical {border-radius:3px;background:#525356;min-height:32px;}
QScrollBar::add-line:vertical,QScrollBar::sub-line:vertical,QScrollBar::add-page:vertical,QScrollBar::sub-page:vertical {height:0;background:transparent;}
QToolTip {padding:5px;border:1px solid #626366;color:#f4f3ef;background:#353639;}
QProgressBar {background:#414347;border:0;border-radius:2px;height:4px;}
QProgressBar::chunk {background:#ff875c;border-radius:2px;}
QCheckBox {spacing:8px;}
QCheckBox::indicator {width:15px;height:15px;background:#191a1c;border:1px solid #66676a;border-radius:4px;}
QCheckBox::indicator:checked {background:#ff875c;border:3px solid #965035;}
"""
def theme(app):
    app.setStyle('Fusion')
    if app.platformName()=='offscreen':
        for f in ['msyh.ttc','msyhbd.ttc','segoeui.ttf','seguisb.ttf','segoeuib.ttf']:
            QFontDatabase.addApplicationFont('C:/Windows/Fonts/'+f)
    app.setFont(font());app.setWindowIcon(icon('brand',INK,64))
    pal=app.palette()
    for role,tone in [(QPalette.Base,RECESS),(QPalette.Window,BASE),(QPalette.Text,INK),(QPalette.WindowText,INK),(QPalette.Button,PANEL),(QPalette.ButtonText,INK),(QPalette.Highlight,'#a94f30'),(QPalette.HighlightedText,INK)]:
        pal.setColor(role,QColor(tone))
    app.setPalette(pal);app.setStyleSheet(STYLE.replace(':focus-visible',':focus'))
