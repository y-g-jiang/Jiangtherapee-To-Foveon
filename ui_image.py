"""Native-pixel, synchronized split views and processing filmstrip."""
from PySide6.QtCore import Signal,QRect,QTimer
from PySide6.QtGui import QPainterPath,QLinearGradient
from ui_style import *
from desktop_core import STAGES,STAGE_LABELS
import numpy as np

def photo_fill(p,image,box):
    area=QRectF(box);scale=max(area.width()/image.width(),area.height()/image.height())
    src=QRectF(0,0,area.width()/scale,area.height()/scale)
    src.moveCenter(QPointF(image.width()/2,image.height()/2))
    p.drawImage(area,image,src)
def rect(p,r,rad,bg,line=None,width=1):
    p.setBrush(QColor(bg));p.setPen(Qt.NoPen if line is None else QPen(QColor(line),width))
    p.drawRoundedRect(QRectF(r),rad,rad)
def word(p,r,text,size=13,color=INK,center=True,strong=False,latin=False):
    p.setFont(font(size,strong,'Segoe UI' if latin else 'Microsoft YaHei UI'));p.setPen(QColor(color))
    p.drawText(QRectF(r),Qt.AlignCenter if center else Qt.AlignVCenter|Qt.AlignLeft,text)
class Histogram(QWidget):
    def __init__(self):
        super().__init__()
        self.setFixedHeight(89);self.curves=None
        self.setToolTip('当前处理阶段的全图 RGB 直方图，按显示值抽样，纵轴采用平方根刻度。')
    def set_data(self,arr):
        self.curves=None
        if arr is not None:
            v=np.sqrt(np.maximum(arr.astype(float),0))
            v=np.stack([np.convolve(x,[.12,.25,.26,.25,.12],mode='same') for x in v])
            self.curves=np.minimum(1,v/max(1,np.percentile(v,99.6)*1.04))
        self.update()
    def paintEvent(self,event):
        with QPainter(self) as p:
            p.setRenderHint(QPainter.Antialiasing);w=self.width();h=self.height()
            rect(p,self.rect(),5,'#17181a')
            p.setPen(QPen(QColor('#333438'),1))
            for i in range(1,4):
                p.drawLine(QPointF(i*w/4,0),QPointF(i*w/4,h));p.drawLine(QPointF(0,i*h/4),QPointF(w,i*h/4))
            if self.curves is None:return
            p.setCompositionMode(QPainter.CompositionMode_Plus)
            for vals,light,ink in zip(self.curves,['#c13828','#27b557','#305ee3'],['#f36654','#5ada82','#608fff']):
                path=QPainterPath();path.moveTo(0,h-1)
                for i,v in enumerate(vals):path.lineTo(1+i*(w-2)/255,h-1-v*(h-5))
                path.lineTo(w-1,h)
                shade=QColor(light);shade.setAlpha(91);p.fillPath(path,shade)
                edge=QColor(ink);edge.setAlpha(118);p.setPen(QPen(edge,1.05));p.drawPath(path)
class Thumb(QPushButton):
    def __init__(self,i):
        super().__init__();self.i=i;self.im=None
        self.setCursor(Qt.PointingHandCursor);self.setCheckable(True)
        self.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Expanding);self.setMinimumWidth(24)
        self.setAccessibleName(STAGE_LABELS[i]);self.setToolTip(str(i+1)+'  ·  '+['观察解码结果','剔除孤立异常值','观察联合降噪后的三层底色','明暗增益固定为 1','应用当前反差系数，未做末级锐化','只增加限幅锐化','应用高光保护、饱和度与通道增益'][i])
    def set_image(self,v):self.im=v;self.update()
    def paintEvent(self,event):
        with QPainter(self) as p:
            p.setRenderHints(QPainter.Antialiasing|QPainter.SmoothPixmapTransform)
            w,h=self.width(),self.height()
            active=self.isChecked();area=QRectF(1.2,1.2,w-2.4,h-29)
            rect(p,area,5,'#18191a')
            if self.im is not None:
                p.save();path=QPainterPath();path.addRoundedRect(area,5,5);p.setClipPath(path)
                photo_fill(p,self.im,area)
                if not active:p.fillRect(area,QColor(0,0,0,5 if self.underMouse() else 25))
                p.restore()
            else:draw_icon(p,QRectF(w/2-9,area.height()/2-9,18,18),'layers','#535457')
            p.setBrush(Qt.NoBrush)
            p.setPen(QPen(QColor(ORANGE if active else ('#acadaf' if self.underMouse() else '#424346')),2 if active else 1))
            p.drawRoundedRect(area,5,5)
            clr=ORANGE if active else (INK if self.underMouse() else '#c7c7ca')
            title=STAGE_LABELS[self.i];num=str(self.i+1).zfill(2)
            word(p,QRectF(0,h-24,w,23),(num+'  ' if w>87 else '')+title,12,clr,True,active)
class Canvas(QWidget):
    pixel=Signal(str)
    changed=Signal()
    zone=Signal()
    def __init__(self):
        super().__init__();self.setMouseTracking(True);self.setMinimumSize(280,150)
        self.before=None;self.after=None;self.frame='split';self.ratio=.5;self.isfit=True;self.scale=1.
        self.cx=self.cy=0.;self.drag='';self.pressed=False;self.light=False;self.letters=('解码原图','最终输出')
        self.setCursor(Qt.OpenHandCursor);self.setFocusPolicy(Qt.ClickFocus)
        self.previews={};self.pin=None;self.spot=None;self.tipTimer=QTimer(self);self.tipTimer.setSingleShot(True)
        self.tipTimer.timeout.connect(self.hide_spot)
    def hide_spot(self):self.spot=None;self.update()
    def canvas_size(self):return (self.before.width(),self.before.height()) if self.before else (1,1)
    def put(self,before):
        self.previews.clear();self.before=before;self.after=before;self.ratio=.5;self.pin=None;self.spot=None;self.pressed=False;self.fit()
    def set_mode(self,key):
        self.frame=key;self.limit();self.changed.emit();self.update()
    def pane(self,i=0):
        if self.frame=='dual':
            w=(self.width()-6)/2
            return QRectF(0 if i==0 else w+6,0,w,self.height())
        return QRectF(self.rect())
    def zoom(self):
        if self.before is None:return 1.
        w,h=self.canvas_size();r=self.pane()
        return min((r.width()-28)/w,(r.height()-28)/h) if self.isfit else self.scale/self.devicePixelRatioF()
    def fit(self):
        self.isfit=True;w,h=self.canvas_size();self.cx=w/2;self.cy=h/2
        self.changed.emit();self.zone.emit();self.update()
    def limit(self):
        if not self.before:return
        w,h=self.canvas_size();p=self.pane();s=self.zoom()
        x=min(w/2,(p.width()-16)/s/2);y=min(h/2,(p.height()-16)/s/2)
        self.cx=min(w-x,max(x,self.cx));self.cy=min(h-y,max(y,self.cy))
    def aim(self,x,y,scale):
        self.cx=x;self.cy=y;self.isfit=False;self.scale=scale
        self.limit();self.changed.emit();self.zone.emit();self.update()
    def wheel_zoom(self,scale,pt=None):
        if not self.before:return
        rect=self.pane(int(pt is not None and pt.x()>self.width()/2))
        pivot=pt if pt is not None else rect.center()
        delta=pivot-rect.center()
        prev=self.zoom()
        w,h=self.canvas_size()
        mn=min(.04,min((rect.width()-28)/w,(rect.height()-28)/h)*self.devicePixelRatioF())
        self.isfit=False;self.scale=min(32,max(mn,scale))
        fac=1/prev-1/self.zoom()
        self.cx+=delta.x()*fac;self.cy+=delta.y()*fac
        self.limit();self.changed.emit();self.zone.emit();self.update()
    def zoom_by(self,k,pt=None):self.wheel_zoom(self.zoom()*self.devicePixelRatioF()*k,pt)
    def bounds(self,i):
        w,h=self.canvas_size();r=self.pane(i);z=self.zoom()
        at=r.center()-QPointF(self.cx*z,self.cy*z)
        d=self.devicePixelRatioF()
        return QRectF(round(at.x()*d)/d,round(at.y()*d)/d,w*z,h*z)
    def pixelpos(self,pt):
        b=self.bounds(int(pt.x()>self.width()/2));z=self.zoom();q=QPointF(pt)-b.topLeft()
        return q.x()/z,q.y()/z
    def wheelEvent(self,e):
        ticks=e.angleDelta().y()/120 if e.angleDelta().y() else e.pixelDelta().y()/100
        self.zoom_by(1.25**max(-3,min(3,ticks)),e.position());e.accept()
    def mouseDoubleClickEvent(self,e):
        if not self.before:return
        self.drag=''
        if self.isfit or abs(self.scale-1.)>.001:self.aim(*self.pixelpos(e.position()),1.)
        else:self.fit()
    def mousePressEvent(self,e):
        if not self.before:return
        pt=e.position()
        if e.button()==Qt.RightButton or e.modifiers()&Qt.ShiftModifier:
            x,y=self.pixelpos(pt);w,h=self.canvas_size()
            if 0<=x<w and 0<=y<h:
                self.pin=(x,y);self.spot=pt;self.tipTimer.start(1000);self.zone.emit();self.update()
            return
        if self.frame=='split' and not self.pressed and abs(pt.x()-self.ratio*self.width())<15:
            self.drag='slide';self.setCursor(Qt.SplitHCursor)
        else:
            self.drag='pan';self.setCursor(Qt.ClosedHandCursor)
            self.base=pt;self.origin=(self.cx,self.cy)
    def leaveEvent(self,e):self.pixel.emit('')
    def mouseMoveEvent(self,e):
        if not self.before:return
        pt=e.position()
        if self.drag=='slide':
            self.ratio=max(.035,min(.965,pt.x()/self.width()));self.update()
        elif self.drag=='pan':
            dx=(pt-self.base)/self.zoom();self.cx=self.origin[0]-dx.x();self.cy=self.origin[1]-dx.y()
            self.limit();self.update()
        else:self.setCursor(Qt.SplitHCursor if self.frame=='split' and abs(pt.x()-self.width()*self.ratio)<15 else Qt.OpenHandCursor)
        x,y=self.pixelpos(pt);w,h=self.canvas_size()
        if 0<=x<w and 0<=y<h:
            first=self.pressed or (self.frame=='dual' and pt.x()<self.width()/2) or (self.frame=='split' and pt.x()<self.ratio*self.width())
            r,g,b,_=(self.before if first else self.after).pixelColor(int(x),int(y)).getRgb()
            source='对照' if first else '显影'
            self.pixel.emit(f'{source}     X  {int(x)}     Y  {int(y)}      ·      R  {r}     G  {g}     B  {b}')
        else:self.pixel.emit('')
    def mouseReleaseEvent(self,e):
        if self.drag=='pan':self.zone.emit()
        self.drag='';self.setCursor(Qt.OpenHandCursor)
    def resizeEvent(self,e):
        if self.before:self.limit();self.changed.emit()
        super().resizeEvent(e)
    def tag(self,p,x,text,right=False):
        p.setFont(font(12,True))
        w=p.fontMetrics().horizontalAdvance(text)+24
        r=QRectF(x-w if right else x,15,w,28)
        rect(p,r,5,'#cd18191b','#51898989')
        word(p,r,text,12,INK,True,True)
    def paintEvent(self,e):
        with QPainter(self) as p:
            p.fillRect(self.rect(),QColor('#ffffff' if self.light else '#121315'))
            if not self.before:return
            p.setRenderHint(QPainter.Antialiasing)
            p.setRenderHint(QPainter.SmoothPixmapTransform,self.zoom()*self.devicePixelRatioF()<.99995)
            w,h=self.width(),self.height();cut=round(w*self.ratio)
            def draw(img,i,clip):
                p.save();p.setClipRect(clip)
                target=self.bounds(i)
                if self.zoom()*self.devicePixelRatioF()<.47:
                    # Downsample only for the monitor. Use the full-resolution rendering for sampling and zoom.
                    dim=QSize(max(1,round(target.width()*self.devicePixelRatioF())),max(1,round(target.height()*self.devicePixelRatioF())))
                    key=(img.cacheKey(),dim.width(),dim.height())
                    if key not in self.previews:
                        if len(self.previews)>=3:self.previews.pop(next(iter(self.previews)))
                        self.previews[key]=img.scaled(dim,Qt.IgnoreAspectRatio,Qt.SmoothTransformation)
                    img=self.previews[key]
                p.drawImage(target,img)
                p.restore()
            if self.frame=='dual':
                draw(self.before,0,self.pane(0));draw(self.before if self.pressed else self.after,1,self.pane(1))
                p.fillRect(QRectF((w-6)/2,0,6,h),QColor(BASE))
            elif self.pressed:draw(self.before,0,self.pane())
            elif self.frame=='single':draw(self.after,0,self.pane())
            else:
                draw(self.before,0,QRectF(0,0,cut,h));draw(self.after,0,QRectF(cut,0,w-cut,h))
                p.fillRect(QRectF(cut-1.5,0,3,h),QColor(0,0,0,78))
                p.fillRect(QRectF(cut-.7,0,1.4,h),QColor('white'))
                rect(p,QRectF(cut-14,h/2-14,28,28),14,'#fafafa','#b8222324')
                p.setPen(QPen(QColor('#18191a'),1.6,Qt.SolidLine,Qt.RoundCap))
                for d in (-1,1):
                    for s in (-1,1):p.drawLine(QPointF(cut+d*7,h/2),QPointF(cut+d*3,h/2+s*4))
            if self.frame!='single' or self.pressed:self.tag(p,16,self.letters[0])
            if not self.pressed:self.tag(p,w-16,self.letters[1],True)
            if self.spot:
                p.setBrush(Qt.NoBrush);p.setPen(QPen(QColor(ORANGE),2))
                p.drawEllipse(self.spot,11,11)
class Sample(QPushButton):
    def __init__(self,camera,meta,image):
        super().__init__();self.camera=camera;self.meta=meta;self.image=image
        self.setFixedSize(248,78);self.setStyleSheet('min-height:76px;max-height:76px;padding:0;');self.setCursor(Qt.PointingHandCursor)
        self.setAccessibleName(camera)
    def paintEvent(self,e):
        with QPainter(self) as p:
            p.setRenderHints(QPainter.Antialiasing|QPainter.SmoothPixmapTransform)
            rect(p,self.rect().adjusted(1,1,-1,-1),9,'#2a2b2e' if self.underMouse() else '#222326',ORANGE if self.underMouse() else '#383a3e')
            r=QRectF(10,10,58,58)
            if not self.image.isNull():
                p.save();path=QPainterPath();path.addRoundedRect(r,5,5);p.setClipPath(path);photo_fill(p,self.image,r);p.restore()
            word(p,QRectF(80,13,151,24),self.camera,14,INK,False,True,True)
            word(p,QRectF(80,39,155,22),self.meta,12,SUB,False,False,True)
            draw_icon(p,QRectF(221,32,14,14),'right',SUB)
