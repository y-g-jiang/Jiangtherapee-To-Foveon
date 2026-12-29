"""Jiangtherapee To Foveon · desktop editor."""
import os,sys,time,copy,tempfile,traceback
from pathlib import Path
ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT/'qt_runtime'))
os.environ.update(TEMP='E:/Temp/bcm18',TMP='E:/Temp/bcm18',NUMBA_CACHE_DIR=str(ROOT/'cache/numba'),OPENBLAS_NUM_THREADS='1')
sys.dont_write_bytecode=True
if sys.stdout is None:sys.stdout=open(os.devnull,'w')
if sys.stderr is None:sys.stderr=open(os.devnull,'w')
from PySide6.QtCore import QTimer,QUrl,QEvent
from PySide6.QtWidgets import (QMainWindow,QFileDialog,QMessageBox,QProgressBar,QMenu,QButtonGroup,QStackedWidget,
 QLineEdit,QDoubleSpinBox)
from PySide6.QtGui import QKeySequence,QShortcut,QDesktopServices
from ui_style import *
from ui_image import Canvas,Thumb,Sample
from ui_develop import Develop,Export,new_output
from desktop_core import *

def sample_paths():
    results=[]
    refs=[('5DII_Merrill','Canon 5D Mark II','CR2   /   5616 × 3744',(1379.5,1482.5)),
          ('DP1M_CAMF','SIGMA DP1 Merrill','X3F   /   4704 × 3136',(1134,1236))]
    for stem,title,data,center in refs:
        try:
            stub=ROOT/'examples'/stem
            src=Path(json.loads(stub.with_suffix('.jtf.json').read_text(encoding='utf8'))['input'])
            if src.is_file():results.append((src,title,data,center,stub.with_suffix('.jpg')))
        except (OSError,KeyError,ValueError):pass
    return results
def timer(delay,fn):
    t=QTimer();t.setSingleShot(True);t.setInterval(delay);t.timeout.connect(fn);return t
class Studio(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle('Jiangtherapee To Foveon')
        self.setMinimumSize(1020,640);self.resize(1480,930)
        self.setAcceptDrops(True)
        self.config=cfg();self.source=None;self.meta=None;self.idx=0;self.rev=0;self.original=None
        self.history=[];self.future=[];self.lastkey='';self.lasttime=0
        self.rendering=False;self.busy='';self.shutting=False;self.job=None;self.saved_path=None
        self.samples=sample_paths();self.focus_points={s[0]:s[3] for s in self.samples}
        self.debounce=timer(120,self.request_preview);self.film_timer=timer(140,self.refresh_strip)
        self.toast_timer=timer(5500,self.hide_notice)
        self.worker=Worker();self.worker.event.connect(self.receive)
        self.worker.finished.connect(self.shutdown_ready)
        body=QWidget();self.setCentralWidget(body)
        layout=box(True,parent=body)
        self.top=QFrame();self.top.setObjectName('top');self.top.setFixedHeight(64)
        layout.addWidget(self.top)
        head=box(False,(20,0,18,0),8,self.top)
        head.addWidget(pic('brand',31,ORANGE));head.addSpacing(2)
        head.addWidget(lab('Jiangtherapee','title'))
        self.sub=lab('To Foveon','subtitle');head.addWidget(self.sub)
        head.addSpacing(11);head.addWidget(bar());head.addSpacing(9)
        self.openbutton=btn('  打开原片','folder','打开 RAW    Ctrl+O','plain',18,self.browse)
        head.addWidget(self.openbutton)
        self.recent=btn('','down','切换本机样张与最近打开的文件',dim=15,fn=self.source_menu)
        self.last_files=[];head.addWidget(self.recent);head.addSpacing(4)
        self.filename=lab('','secondary')
        self.filename.setMinimumWidth(0);self.filename.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Preferred)
        head.addWidget(self.filename,1)
        self.undo=btn('','undo','撤销    Ctrl+Z',fn=lambda:self.undo_redo(False))
        self.redo=btn('','redo','重做    Ctrl+Y',fn=lambda:self.undo_redo(True))
        self.reset_btn=btn('  重置','reset','恢复当前预设，保留解码方式',fn=self.reset)
        for b in (self.undo,self.redo,self.reset_btn):head.addWidget(b)
        head.addSpacing(5);head.addWidget(bar());head.addSpacing(9)
        self.exportbtn=btn('  导出 DNG','export','直接另存为三通道 DNG    Ctrl+S','primary',18,self.quick_export);head.addWidget(self.exportbtn)
        self.saveas=btn('','down','另存为与附加选项    Ctrl+Shift+S',dim=16,fn=self.export_dialog);head.addWidget(self.saveas)
        self.last_receipt=None
        self.notice=QFrame();self.notice.setStyleSheet('QFrame {background:#392f2b;} QLabel {color:#ffceb5;}')
        nl=box(False,(18,5,12,5),10,self.notice)
        self.notice_msg=lab('');self.notice_msg.setWordWrap(True);nl.addWidget(self.notice_msg,1)
        self.reveal=btn('打开文件夹','folder',role='link',fn=self.reveal_file);nl.addWidget(self.reveal)
        nl.addWidget(btn('','close','关闭消息',fn=self.hide_notice))
        self.notice.hide();layout.addWidget(self.notice)
        mid=box();layout.addLayout(mid,1)
        self.pages=QStackedWidget();mid.addWidget(self.pages,1)
        self.panel=Develop();mid.addWidget(self.panel)
        self.panel.colorRequest.connect(self.color_action)
        self.panel.edited.connect(self.modify);self.panel.resetRequested.connect(self.reset_field)
        self.panel.preset.activated.connect(lambda _:self.apply_preset(self.panel.preset.currentData()))
        self.panel.decode.activated.connect(lambda _:self.decoder(self.panel.decode.currentData()))
        self.panel.x3check.clicked.connect(lambda x:self.decoder(self.config['decode'],not x))
        self.panel.conf.clicked.connect(self.menu)
        self.make_start();self.make_edit()
        self.footer=QFrame();self.footer.setObjectName('foot');self.footer.setFixedHeight(37);layout.addWidget(self.footer)
        row=box(False,(15,0,15,0),10,self.footer)
        row.addWidget(pic('chip',15,SUB));self.device=lab('wgpu','secondary')
        row.addWidget(self.device);row.addWidget(bar(True,13))
        self.speeds=lab('就绪','secondary');row.addWidget(self.speeds)
        self.progress=QProgressBar();self.progress.setFixedSize(150,5);self.progress.setTextVisible(False)
        row.addWidget(self.progress);self.progress.hide()
        self.stop=btn('取消',role='link',fn=self.cancel);self.stop.hide();row.addWidget(self.stop)
        row.addStretch(1)
        self.info=lab('','secondary');self.info.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Preferred)
        self.info.setAlignment(Qt.AlignRight|Qt.AlignVCenter);row.addWidget(self.info,6)
        row.addWidget(bar(True,13));row.addWidget(btn('','keys','鼠标操作与快捷键    F1',fn=self.guide))
        row.addWidget(bar(True,13))
        row.addWidget(btn('★ Star','', '在 GitHub 上给本项目点 Star',role='link',fn=lambda:QDesktopServices.openUrl(QUrl('https://github.com/y-g-jiang/Jiangtherapee-To-Foveon'))))
        row.addWidget(btn('♥ 捐助','', '捐助支持后续开发（二维码）',role='link',fn=lambda:QDesktopServices.openUrl(QUrl('https://github.com/y-g-jiang/Support_Me_QR_Code'))))
        self.keys=[]
        for seq,fn in [('Ctrl+O',self.browse),('Ctrl+S',self.quick_export),('Ctrl+Shift+S',self.export_dialog),('Ctrl+Z',lambda:self.undo_redo(False)),
                         ('Ctrl+Y',lambda:self.undo_redo(True)),('Ctrl+Shift+Z',lambda:self.undo_redo(True)),('Ctrl+0',self.canvas.fit),
                         ('Ctrl+1',lambda:self.canvas.wheel_zoom(1)),('F1',self.guide)]:
            key=QShortcut(QKeySequence(seq),self);key.activated.connect(fn);self.keys.append(key)
        QApplication.instance().installEventFilter(self)
        self.panel.sync(self.config,None)
        self.sync_buttons();self.worker.start()
    def make_start(self):
        frame=QFrame();frame.setStyleSheet('QFrame#landing {background:#17181a;}');frame.setObjectName('landing')
        self.pages.addWidget(frame)
        lay=box(True,(18,14,18,20),0,frame);lay.addStretch(5)
        def centered(item):lay.addWidget(item,0,Qt.AlignHCenter)
        centered(pic('brand',58,ORANGE));lay.addSpacing(21)
        centered(lab('拖入一张相机原片','headline'));lay.addSpacing(10)
        centered(lab('保留原生像素间距，显影为 16 位线性 DNG','secondary'));lay.addSpacing(24)
        self.pick=btn('  选择 RAW 文件','folder',role='primary',fn=self.browse)
        self.pick.setFixedHeight(40);centered(self.pick);lay.addSpacing(13)
        centered(lab('CR2  /  CR3  /  NEF  /  ARW  /  RW2  /  DNG  /  X3F  等','muted'))
        self.demo_buttons=[]
        if self.samples:
            lay.addSpacing(46);centered(lab('打开本机实拍样张','secondary'));lay.addSpacing(13)
            demos=box(gap=14);demos.addStretch();lay.addLayout(demos)
            for k,(p,name,details,at,preview) in enumerate(self.samples):
                im=QImage(str(preview))
                if not im.isNull():
                    w,h=im.width(),im.height()
                    if k==0:im=im.copy(int(w*.60),int(h*.002),int(w*.18),int(w*.18))
                    else:im=im.copy(int(w*.19),int(h*.30),int(w*.128),int(w*.128))
                demo=Sample(name,details,im);demo.clicked.connect(lambda _=False,src=p:self.load(src))
                demos.addWidget(demo);self.demo_buttons.append(demo)
            demos.addStretch()
        lay.addStretch(6)
    def make_edit(self):
        edit=QWidget();self.pages.addWidget(edit);lay=box(True,parent=edit)
        self.tools=QFrame();self.tools.setObjectName('tools');self.tools.setFixedHeight(50)
        lay.addWidget(self.tools);row=box(False,(14,0,14,0),5,self.tools)
        self.segments=QFrame();self.segments.setObjectName('segment')
        self.segments.setFixedHeight(34);inner=box(False,(3,3,3,3),2,self.segments)
        row.addWidget(self.segments);self.modes=QButtonGroup(self)
        self.canvas=Canvas()
        for i,(mode,label) in enumerate([('single','单图'),('split','滑动对比'),('dual','并排')]):
            b=btn(' '+label,mode,role='segment',dim=16,fn=lambda k=mode:self.canvas.set_mode(k))
            b.setCheckable(True);self.modes.addButton(b,i);inner.addWidget(b)
        self.modes.button(1).setChecked(True)
        row.addSpacing(4)
        self.lock=btn('','pin','固定当前结果为左侧对照，再次点击恢复原图',fn=self.pin_reference)
        self.lock.setCheckable(True);row.addWidget(self.lock)
        self.paper=btn('','contrast','切换纯白与深灰背景',fn=self.light);self.paper.setCheckable(True);row.addWidget(self.paper)
        row.addStretch()
        self.target=btn('  版画','cross','定位同一处印刷人像',role='small',fn=self.portrait)
        row.addWidget(self.target);row.addWidget(bar(True,16));row.addSpacing(2)
        self.fitbtn=btn('  适应','fit','全图    Ctrl+0',role='small',fn=self.canvas.fit);self.fitbtn.setCheckable(True)
        row.addWidget(self.fitbtn)
        self.native=btn('100%','',tip='原生像素    Ctrl+1',role='small',fn=lambda:self.canvas.wheel_zoom(1));self.native.setCheckable(True)
        row.addWidget(self.native);row.addSpacing(1)
        row.addWidget(btn('','minus','缩小',dim=16,fn=lambda:self.canvas.zoom_by(.8)))
        self.zoomlab=lab('100%','value');self.zoomlab.setFixedWidth(52);self.zoomlab.setAlignment(Qt.AlignCenter)
        row.addWidget(self.zoomlab)
        row.addWidget(btn('','plus','放大',dim=16,fn=lambda:self.canvas.zoom_by(1.25)))
        lay.addWidget(self.canvas,1)
        self.canvas.pixel.connect(self.pixel);self.canvas.changed.connect(self.reflect_zoom)
        self.canvas.zone.connect(lambda:self.film_timer.start())
        self.film=QFrame();self.film.setObjectName('film');self.film.setFixedHeight(151);lay.addWidget(self.film)
        films=box(True,(16,8,16,8),5,self.film)
        head=box(gap=7);head.addWidget(pic('layers',15));head.addWidget(lab('处理阶段','strong'))
        self.focusLabel=lab('右键取样，七步同步','muted');head.addSpacing(6);head.addWidget(self.focusLabel)
        self.unlock=btn('跟随视图',role='link',fn=self.unpin);head.addWidget(self.unlock);self.unlock.hide()
        head.addStretch()
        head.addWidget(lab('按住空格查看对照','secondary'));films.addLayout(head)
        strip=box(gap=9);films.addLayout(strip,1)
        self.thumbs=[]
        for i,stage in enumerate(STAGES):
            t=Thumb(i);self.thumbs.append(t);strip.addWidget(t,1);t.clicked.connect(lambda checked=False,k=stage:self.stage(k))
    def pixel(self,line):
        if not self.busy:self.info.setText(line or '滚轮缩放    ·    拖动平移    ·    右键取样')
    def reflect_zoom(self):
        z=self.canvas.zoom()*self.canvas.devicePixelRatioF()
        self.zoomlab.setText(f'{z*100:.1f}%' if z<.5 else f'{z*100:.0f}%')
        self.fitbtn.setChecked(self.canvas.isfit)
        self.native.setChecked(not self.canvas.isfit and abs(z-1.)<1e-5)
    def pin_reference(self):
        if not self.source:return
        self.canvas.before=self.canvas.after if self.lock.isChecked() else self.original
        self.canvas.letters=('固定对照' if self.lock.isChecked() else '解码原图',self.canvas.letters[1])
        self.canvas.update()
    def light(self):self.canvas.light=self.paper.isChecked();self.canvas.update()
    def portrait(self):
        if self.source in self.focus_points:
            xy=self.focus_points[self.source];self.canvas.pin=xy
            self.canvas.aim(*xy,round(max(1,min(8,self.canvas.height()*self.devicePixelRatioF()/142))))
    def unpin(self):self.canvas.pin=None;self.refresh_strip()
    def center(self):return self.canvas.pin or (self.canvas.cx,self.canvas.cy)
    def busy_state(self,mode):
        self.busy=mode
        for w in [self.openbutton,self.recent,self.panel,self.pick,self.film,self.tools]+self.demo_buttons:w.setEnabled(not mode)
        self.progress.setVisible(bool(mode));self.stop.setVisible(bool(mode));self.stop.setEnabled(True)
        self.stop.setText('取消');self.sync_buttons()
        if mode:
            self.hide_notice();self.progress.setRange(0,0)
            self.speeds.setText('打开原片…' if mode=='open' else '准备导出…')
            self.info.setText('')
        else:self.pixel('')
    def cancel(self):
        self.worker.abort();self.stop.setEnabled(False);self.stop.setText('正在停止…')
    def sync_buttons(self):
        idle=not self.busy
        self.undo.setEnabled(idle and bool(self.history));self.redo.setEnabled(idle and bool(self.future))
        self.reset_btn.setEnabled(idle)
        self.exportbtn.setEnabled(idle and bool(self.source) and not self.rendering)
        self.saveas.setEnabled(self.exportbtn.isEnabled())
        self.lock.setEnabled(idle and bool(self.source) and not self.rendering)
        for i,b in enumerate(self.thumbs):b.setChecked(self.config['stage']==STAGES[i])
    def source_menu(self):
        menu=QMenu(self)
        menu.addAction('打开原片…',self.browse)
        if self.samples:menu.addSeparator()
        for path,title,_,_,_ in self.samples:
            a=menu.addAction(title+'    '+path.suffix[1:].upper())
            a.triggered.connect(lambda checked=False,src=path:self.load(src));a.setEnabled(path!=self.source)
        recent=[p for p in self.last_files if p!=self.source and p not in self.focus_points and p.is_file()]
        if recent:menu.addSeparator()
        for path in recent:
            a=menu.addAction(path.name);a.setToolTip(str(path));a.triggered.connect(lambda checked=False,src=path:self.load(src))
        menu.exec(self.recent.mapToGlobal(self.recent.rect().bottomLeft()))
        menu.deleteLater()
    def browse(self):
        if self.busy:return
        location=str(self.source.parent if self.source else Path('E:/UserData/bcm18/Downloads'))
        pat=' '.join('*'+s for s in sorted(TYPES))
        name,_=QFileDialog.getOpenFileName(self,'打开相机原片',location,'相机 RAW ('+pat+');;所有文件 (*)')
        if name:self.load(Path(name))
    def load(self,path,config=None):
        if self.busy:return
        c=copy.deepcopy(config or self.config);path=Path(path)
        if path.suffix.lower()=='.x3f':c['decode']='adc'
        self.debounce.stop();self.film_timer.stop()
        self.rev+=1;self.rendering=False;self.busy_state('open')
        self.info.setText(path.name)
        self.worker.push('open',source=path,config=c,rev=self.rev)
    def decoder(self,d,no_camf=None):
        c=copy.deepcopy(self.config);c['decode']=d
        if no_camf is not None:c['no_camf_profile']=no_camf
        self.apply_config(c)
    def apply_config(self,c):
        if self.busy:return
        if self.source and self.source.suffix.lower()=='.x3f':c['decode']='adc'
        if (c['decode'],c['no_camf_profile'])!=(self.config['decode'],self.config['no_camf_profile']):
            if self.source:self.load(self.source,c);return
            self.history.clear();self.future.clear()
        elif c!=self.config:self.remember('')
        self.config=c;self.sync()
    def modify(self,k,v):
        if self.busy:return
        try:
            vals=pp.settings(self.config['preset'],self.config['settings']|{k:v})
            if vals==self.config['settings']:return
            self.remember(k)
            self.config['settings']=vals;self.sync(False)
        except Exception as e:
            self.panel.entries[k].assign(self.config['settings'][k]);self.note(str(e))
    def remember(self,key):
        if not key or key!=self.lastkey or time.monotonic()-self.lasttime>.55:
            self.history.append(copy.deepcopy(self.config));self.history=self.history[-64:]
        self.lastkey=key;self.lasttime=time.monotonic();self.future.clear()
    def undo_redo(self,redo):
        take,put=(self.future,self.history) if redo else (self.history,self.future)
        if self.busy or not take:return
        put.append(copy.deepcopy(self.config));self.config=take.pop();self.lastkey='';self.sync()
    def color_action(self,enabled):
        import color_profile as color
        c=copy.deepcopy(self.config)
        if enabled:
            c['settings'].update(color.STANDARD)
            if c['settings']['blend']==0:c['settings']['blend']=1.
            if c['preset']=='standard':c['preset']='dp1m'
        else:
            c['settings'].update({k:v[0] for k,v in color.SPEC.items()})
            if c['preset']=='dp1m':c['preset']='standard'
        c['stage']='final'
        self.apply_config(c)
    def reset_field(self,key):
        self.modify(key,pp.settings(self.config['preset'])[key])
    def reset(self):
        self.apply_preset(self.config['preset'])
    def apply_preset(self,key):
        self.apply_config(cfg(key,'final' if key=='dp1m' else self.config['stage'],self.config['decode'],skip=self.config['no_camf_profile']))
        if key=='dp1m':
            self.panel.tabs.button(1).setChecked(True);self.panel.stack.setCurrentIndex(1)
    def stage(self,k):
        if self.busy:return
        self.config['stage']=k;self.sync()
    def sync(self,immediate=True):
        self.panel.sync(self.config,self.meta)
        if self.source:
            self.rendering=True;self.rev+=1
            self.speeds.setText('正在显影…');self.film_timer.stop()
            self.debounce.start(1 if immediate else 130)
        self.sync_buttons()
    def request_preview(self):
        if self.source and not self.busy:
            self.worker.push('preview',idx=self.idx,rev=self.rev,config=copy.deepcopy(self.config),center=self.center())
    def refresh_strip(self):
        if not self.source or self.busy:return
        self.focus_state()
        if not self.debounce.isActive():self.worker.push('strip',idx=self.idx,rev=self.rev,config=copy.deepcopy(self.config),center=self.center())
    def focus_state(self):
        locked=self.canvas.pin is not None
        x,y=self.center();self.unlock.setVisible(locked)
        self.focusLabel.setText(f'取样点  {int(x)}, {int(y)}' if locked else '右键取样，七步同步')
    def menu(self):
        menu=QMenu(self)
        menu.addAction('导入参数或上次导出记录…',self.import_json)
        menu.addAction('保存当前参数…',self.save_json)
        menu.addSeparator();menu.addAction('恢复默认 DP1 Merrill',lambda:self.apply_preset('dp1m'))
        menu.exec(self.panel.conf.mapToGlobal(self.panel.conf.rect().bottomRight()))
    def import_json(self,path=None):
        if self.busy:return
        if not path:
            name,_=QFileDialog.getOpenFileName(self,'导入处理参数',str(ROOT/'presets'),'处理参数 (*.json)')
            if not name:return
            path=Path(name)
        try:
            self.apply_config(load_cfg(Path(path)))
            if not self.busy:self.note('已载入 '+Path(path).name,quick=True)
        except Exception as exc:self.note('未载入参数  '+str(exc))
    def save_json(self):
        name,_=QFileDialog.getSaveFileName(self,'另存参数',str(ROOT/'presets'/'自定义.json'),'处理参数 (*.json)',options=QFileDialog.DontConfirmOverwrite)
        if name:
            try:jtf.new_file(name,self.config);self.note('已保存参数  '+name,quick=True)
            except Exception as e:self.note(str(e))
    def quick_export(self):
        if self.busy or self.rendering or not self.source:return
        try:
            dest=new_output(self.source)
            self.start_export(self.config['stage'],dest=dest,preview='standard',jpeg=False,tiff=False,report=False,uncompressed=False)
        except Exception as e:self.note(str(e))
    def export_dialog(self):
        if self.busy or self.rendering or not self.source:return
        d=Export(self,self.source,self.config,self.panel.dims.text())
        if d.exec():self.start_export(d.stage.currentData(),**d.result_data)
        d.deleteLater()
    def start_export(self,k,**options):
        if self.busy or self.rendering or not self.source:return
        c=copy.deepcopy(self.config);c['stage']=k
        self.busy_state('export')
        self.worker.push('export',idx=self.idx,config=c,**options)
    def note(self,txt,path=None,quick=False):
        self.saved_path=path;self.notice_msg.setText(txt);self.notice_msg.setToolTip(str(path) if path else txt)
        self.reveal.setVisible(bool(path));self.notice.show()
        self.toast_timer.stop()
        if quick:self.toast_timer.start()
    def hide_notice(self):self.notice.hide()
    def reveal_file(self):
        if self.saved_path:QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.saved_path.parent)))
    def receive(self,r):
        if self.shutting:return
        event=r['kind']
        if event=='progress':
            self.speeds.setText(r['text']+'…')
            if r['value']>=0:self.progress.setRange(0,100);self.progress.setValue(round(r['value']*100))
            else:self.progress.setRange(0,0)
        elif event in ('error','aborted'):
            if r['op'] in ('preview','strip') and r['rev']!=self.rev:return
            self.busy_state('');self.panel.sync(self.config,self.meta)
            self.rendering=False;self.speeds.setText('已取消' if event=='aborted' else '操作未完成')
            if event=='error':self.note(r['error'])
            if r['op']=='open' and self.source:self.sync()
            else:self.sync_buttons()
        elif event=='loaded':
            same=r['source']==self.source
            prev=(self.canvas.cx,self.canvas.cy,self.canvas.scale,self.canvas.isfit,self.canvas.pin,self.canvas.ratio)
            self.source=r['source'];self.meta=r['meta'];self.idx=r['idx'];self.config=r['config']
            self.last_files=[self.source]+[p for p in self.last_files if p!=self.source][:5]
            self.history.clear();self.future.clear();self.lastkey=''
            self.original,hist=r['original'];self.lock.setChecked(False)
            self.canvas.put(self.original);self.canvas.letters=('解码原图','显影中')
            if same:
                self.canvas.cx,self.canvas.cy,self.canvas.scale,self.canvas.isfit,self.canvas.pin,self.canvas.ratio=prev
                self.canvas.limit()
            else:self.canvas.pin=self.focus_points.get(self.source)
            self.focus_state();self.target.setVisible(self.source in self.focus_points)
            self.pages.setCurrentIndex(1);self.canvas.setFocus();self.reflect_zoom()
            self.filename.setToolTip(str(self.source));self.file_label()
            self.setWindowTitle(self.source.name+'   —   Jiangtherapee To Foveon')
            w,h=self.canvas.canvas_size();self.panel.dims.setText(f'{w} × {h}')
            self.panel.model.setText(self.meta['model'])
            provenance='CAMF 原生三层' if self.meta['decode']=='camf' else self.meta['calibration']
            self.panel.model.setToolTip(self.meta['model']+'\n'+provenance+'  →  16 位三通道 DNG')
            self.panel.sensor.setText(self.source.suffix[1:].upper()+f'   /   {w*h/1e6:.1f} MP')
            self.panel.hist.set_data(hist)
            self.device.setText(r['device'].split(' / ')[0].replace('NVIDIA GeForce ','')+'   ·   wgpu')
            self.device.setToolTip(r['device']+f"    解码耗时 {r['decode_s']:.2f} 秒")
            for b in self.thumbs:b.set_image(None)
            self.busy_state('');self.sync()
        elif event in ('preview','strip'):
            if self.idx!=r['idx'] or self.rev!=r['rev']:return
            if event=='preview':
                self.rendering=False
                self.canvas.after=r['img'];self.canvas.letters=(self.canvas.letters[0],STAGE_LABELS[STAGES.index(self.config['stage'])])
                self.canvas.update();self.panel.hist.set_data(r['hist'])
                self.speeds.setText('已缓存' if r['cached'] else f"GPU  {r['sec']*1000:.0f} ms")
                self.speeds.setToolTip(f"预览总耗时 {r['wall']:.3f} 秒，含显示转换");self.sync_buttons()
            else:
                for b,image in zip(self.thumbs,r['films']):b.set_image(image)
        elif event=='saved':
            self.last_receipt=r['receipt']
            self.busy_state('');self.speeds.setText('核验通过')
            self.note('已导出并逐像素核验    '+r['path'].name,r['path'])
    def file_label(self):
        if self.source:self.filename.setText(self.filename.fontMetrics().elidedText(self.source.name,Qt.ElideMiddle,max(8,self.filename.width()-4)))
    def resizeEvent(self,e):
        super().resizeEvent(e)
        if hasattr(self,'panel'):
            self.panel.setFixedWidth(352 if self.width()>=1270 else 315)
            self.film.setFixedHeight(151 if self.height()>=825 else (133 if self.height()>=730 else 115))
            self.sub.setVisible(self.width()>=1110)
            QTimer.singleShot(0,self.file_label)
    def guide(self):
        QMessageBox.information(self,'操作与快捷键','滚轮以指针为中心缩放，拖动平移\\n双击在原生像素与全图之间切换\\n右键取样，底部七张缩略图跟随同一位置\\n空格按住查看对照，松开回到显影\\n图钉把当前结果固定为对照\\n\\n1 至 7  选择导出节点\\nCtrl + 0  全图    Ctrl + 1  原生像素\\nCtrl + O  打开原片    Ctrl + S  直接保存三通道 DNG    Ctrl + Shift + S  另存为\\nCtrl + Z / Y  撤销或重做\\n\\n双击滑杆或参数名称可恢复预设值。\\n快速预览使用 sRGB 显示曲线，ADC 内嵌预览使用独立显影。'.replace('\\n','\n'))
    def eventFilter(self,obj,e):
        if e.type()==QEvent.WindowDeactivate and obj is self and self.canvas.pressed:
            self.canvas.pressed=False;self.canvas.update()
        if e.type() in (QEvent.KeyPress,QEvent.KeyRelease) and self.source and self.isActiveWindow() and not QApplication.activeModalWidget():
            edit=isinstance(QApplication.focusWidget(),(QDoubleSpinBox,QLineEdit))
            if e.key()==Qt.Key_Space and (not edit or self.canvas.pressed):
                if not e.isAutoRepeat():
                    self.canvas.pressed=e.type()==QEvent.KeyPress;self.canvas.update()
                return True
            if not edit and e.type()==QEvent.KeyPress and not e.modifiers() and Qt.Key_1<=e.key()<=Qt.Key_7:
                self.stage(STAGES[e.key()-Qt.Key_1]);return True
        return super().eventFilter(obj,e)
    def dragEnterEvent(self,e):
        urls=e.mimeData().urls()
        if not self.busy and len(urls)==1 and urls[0].isLocalFile() and Path(urls[0].toLocalFile()).is_file():e.acceptProposedAction()
    def dropEvent(self,e):
        if self.busy:return
        path=Path(e.mimeData().urls()[0].toLocalFile());e.acceptProposedAction()
        if path.suffix.lower()=='.json':self.import_json(path)
        else:self.load(path)
    def closeEvent(self,e):
        if self.worker.isRunning():
            self.shutting=True;self.debounce.stop();self.film_timer.stop();self.worker.finish()
            self.setEnabled(False);self.speeds.setText('正在释放相机和 GPU…');e.ignore()
        else:QApplication.instance().removeEventFilter(self);e.accept()
    def shutdown_ready(self):
        if self.shutting:self.close()

def main():
    app=QApplication(sys.argv);app.setApplicationName('Jiangtherapee To Foveon');theme(app)
    win=Studio()
    if sys.argv[1:]==['--self-check']:
        try:
            win.setAttribute(Qt.WA_DontShowOnScreen,True)
            win.show();app.processEvents()
            assert not win.grab().isNull() and len(win.panel.entries)==38 and len(win.thumbs)==7
            assert win.panel.preset.count()==7 and win.panel.decode.count()==3
            if win.demo_buttons:assert win.demo_buttons[0].height()>=75
            return 0
        finally:
            win.worker.finish();win.worker.wait();win.close()
    def except_ui(t,v,tb):
        if not win.shutting:win.note('操作未完成  '+str(v))
        traceback.print_exception(t,v,tb)
    sys.excepthook=except_ui
    size=app.primaryScreen().availableGeometry().size()
    win.resize(min(1580,max(1020,size.width()-90)),min(990,max(640,size.height()-95)))
    if size.width()<1370 or size.height()<845:win.showMaximized()
    else:win.show()
    if len(sys.argv)>1:
        path=Path(sys.argv[1])
        QTimer.singleShot(0,lambda:win.import_json(path) if path.suffix.lower()=='.json' else win.load(path))
    try:return app.exec()
    finally:
        win.worker.finish();win.worker.wait()
        if 'frida' in sys.modules:sys.modules['frida'].shutdown()
if __name__=='__main__':
    try:sys.exit(main())
    except Exception as e:
        if '--self-check' in sys.argv:raise
        import ctypes
        ctypes.windll.user32.MessageBoxW(None,str(e),'Jiangtherapee To Foveon',16)
        sys.exit(1)
