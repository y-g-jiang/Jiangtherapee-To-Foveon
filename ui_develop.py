"""Parameter editors shared with the console specification."""
from PySide6.QtCore import Signal
from PySide6.QtWidgets import (QDialog,QScrollArea,QStackedWidget,QGridLayout,QCheckBox,QFileDialog,QLineEdit,QMessageBox,QButtonGroup)
from ui_image import Histogram
from ui_style import *
from desktop_core import pp,PRESETS,STAGE_LABELS,STAGES,DECODERS,jtf
import color_profile as color
NAMES={
'spp_color':'适马色彩匹配','spp_tone':'SPP 实测影调','filter_mode':'创意滤镜','filter_mix':'滤镜强度','warmth':'冷暖偏移','tint':'绿／洋红偏移',
'exposure':'曝光补偿','denoise':'联合降噪','chroma':'底色平滑','contrast':'局部反差','sharpness':'末级锐度','blend':'效果混合',
'despeckle':'去斑强度','outlier':'异常值阈值','radius':'搜索半径','adaptive':'边缘切换阈值','spatial':'距离衰减','grid':'平滑网格','direction':'绿色方向性',
'luma':'明暗权重','epsilon':'暗部保护','edge':'边缘容差','luma_filter':'方向滤波','ratio_mix':'明暗比混合','detail_gain':'细节增益',
'threshold':'锐化阈值','relative_limit':'相对增幅上限','absolute_limit':'绝对增幅上限',
'layer_matrix':'线性 RGB → 虚拟三层','layer_scale':'三层白点标尺','noise_a':'噪声常数项','noise_b':'噪声一次项','noise_c':'噪声二次项',
'highlight':'高光去色','highlight_start':'高光起点','highlight_width':'过渡宽度','saturation':'色彩饱和度','rgb_gain':'RGB 增益'}
GROUPS={
'基础':'exposure denoise chroma contrast sharpness blend',
'色彩':'spp_color spp_tone filter_mode filter_mix warmth tint',
'降噪':'despeckle outlier radius adaptive spatial grid direction',
'明暗':'luma epsilon edge luma_filter ratio_mix detail_gain threshold relative_limit absolute_limit',
'三层':'layer_matrix layer_scale noise_a noise_b noise_c',
'输出':'highlight highlight_start highlight_width saturation rgb_gain'}
NOTES=[
'锐度 0 保留标准锐化，−2 完全关闭。双击滑杆可恢复当前预设的数值。',
'色彩在最终输出生效。滤镜为独立模拟，保存为 TIFF 可保留界面色调。',
'网格倍率仅影响底色平滑。绿色方向性仅用于 wgpu 解拜尔。',
'补回明暗时反差固定为 1。选择第 5 步及以后可查看反差调整。',
'上方三行是虚拟三层矩阵。原生 X3F 使用实测三层，跳过虚拟映射。噪声项按三层顺序排列。',
'高光与色彩控制在第 7 步生效。RGB 增益从左到右对应红、绿、蓝。']
assert {k for g in GROUPS.values() for k in g.split()}==set(pp.SPEC)==set(NAMES)
class Param(QWidget):
    edited=Signal(str,object)
    resetRequested=Signal(str)
    def __init__(self,key):
        super().__init__();self.key=key;default,lo,hi,tip=pp.SPEC[key]
        self.setToolTip(tip+f'   [{lo}, {hi}]    ·    '+key)
        self.reset=lambda:self.resetRequested.emit(self.key)
        q=box(True,(0,1,3,3),1,self)
        row=box();q.addLayout(row)
        self.title=lab(NAMES[key])
        self.title.mouseDoubleClickEvent=lambda _:self.reset()
        row.addWidget(self.title);row.addStretch()
        self.vector=isinstance(default,list)
        if self.vector:
            edit=box(True,gap=4);self.cells=[]
            restore=btn('恢复',role='small',fn=self.reset);row.addWidget(restore)
            q.addLayout(edit)
            for i in range(len(default)//3):
                band=box(gap=5);edit.addLayout(band)
                for v in range(3):
                    sp=Number(lo,hi,.00001 if key=='noise_c' else .01,8 if key=='noise_c' else 6)
                    sp.setMinimumWidth(44);sp.setMaximumWidth(270)
                    sp.setSizePolicy(QSizePolicy.Expanding,QSizePolicy.Fixed)
                    sp.setAccessibleName(NAMES[key]+' '+str(len(self.cells)+1))
                    sp.valueChanged.connect(lambda val,n=len(self.cells):self.change(n,val))
                    band.addWidget(sp,1);self.cells.append(sp)
            q.setContentsMargins(0,0,3,9)
        elif key in ('grid','filter_mode'):
            self.menu=Select(color.FILTERS if key=='filter_mode' else {.5:'1/2  网格',.75:'3/4  网格',.875:'7/8  网格',1.:'原生像素'})
            self.menu.setMinimumWidth(140);row.addWidget(self.menu)
            self.menu.activated.connect(lambda _:self.edited.emit(key,self.menu.currentData()))
            q.setContentsMargins(0,4,3,8)
        else:
            precision=0 if isinstance(default,int) or hi>=500 else (3 if key in ('ratio_mix','contrast','detail_gain','epsilon') else 2)
            step=1 if precision==0 else .01
            self.spin=Number(lo,hi,step,precision);self.spin.setAccessibleName(NAMES[key])
            suffix={'exposure':'EV','radius':'px'}.get(key)
            if suffix:row.addWidget(lab(suffix+'  ','muted'))
            row.addWidget(self.spin)
            self.factor=10**precision
            self.track=Slider(round(lo*self.factor),round(hi*self.factor),self.reset)
            self.track.setAccessibleName(NAMES[key]);self.track.setSingleStep(int(step*self.factor))
            q.addWidget(self.track)
            self.track.valueChanged.connect(lambda value:self.scalar(value/self.factor))
            self.spin.valueChanged.connect(self.scalar)
        self.assign(default)
    def change(self,n,value):
        updated=self.value.copy();updated[n]=value;self.value=updated;self.edited.emit(self.key,updated)
    def scalar(self,v):
        if isinstance(pp.SPEC[self.key][0],int):v=int(v)
        self.assign(v);self.edited.emit(self.key,v)
    def assign(self,v):
        self.value=v
        if self.vector:items=zip(self.cells,v)
        elif self.key in ('grid','filter_mode'):self.menu.choose(v);return
        else:items=[(self.spin,v),(self.track,round(v*self.factor))]
        for wid,val in items:
            old=wid.blockSignals(True);wid.setValue(val);wid.blockSignals(old)
class Develop(QFrame):
    colorRequest=Signal(bool)
    edited=Signal(str,object)
    resetRequested=Signal(str)
    def __init__(self):
        super().__init__();self.setObjectName('panel')
        self.setFixedWidth(352)
        layout=box(True,(0,0,0,0),0,self)
        top=box(True,(19,12,19,9),8);layout.addLayout(top)
        hdr=box(gap=7);hdr.addWidget(pic('chart',16));hdr.addWidget(lab('直方图','strong'));hdr.addStretch()
        self.dims=lab('RGB','secondary');hdr.addWidget(self.dims);top.addLayout(hdr)
        self.hist=Histogram();top.addWidget(self.hist)
        self.model=lab('等待原片','secondary');self.model.setMinimumWidth(20)
        self.model.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Preferred)
        cam=box(gap=7);cam.addWidget(pic('camera',16));cam.addWidget(self.model,1)
        self.sensor=lab('','muted');cam.addWidget(self.sensor);top.addLayout(cam)
        layout.addWidget(bar(False))
        selects=box(True,(19,12,19,4),8);layout.addLayout(selects)
        self.decode=Select(DECODERS);self.decode.setAccessibleName('RAW 解码')
        self.decode.setToolTip('切换会重新解码当前原片。GRL-S 需要 CUDA，耗时较长。')
        self.preset=Select(PRESETS);self.preset.setAccessibleName('显影预设')
        self.conf=btn('','more','导入与保存 JSON 参数')
        for index,(title,wid) in enumerate([('解码',self.decode),('预设',self.preset)]):
            row=box(gap=9);name=lab(title,'secondary');name.setFixedWidth(34)
            row.addWidget(name);row.addWidget(wid,1)
            if index:row.addWidget(self.conf)
            selects.addLayout(row)
        tabs=box(False,(14,0,14,0),1);layout.addLayout(tabs)
        self.tabs=QButtonGroup(self);self.stack=QStackedWidget()
        self.entries={};self.notes=[]
        for i,(name,keys) in enumerate(GROUPS.items()):
            b=btn(name,role='tab');b.setCheckable(True)
            self.tabs.addButton(b,i);tabs.addWidget(b,1)
            scroll=QScrollArea();scroll.setWidgetResizable(True)
            scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff);scroll.setFrameShape(QFrame.NoFrame)
            page=QWidget();scroll.setWidget(page);self.stack.addWidget(scroll)
            q=box(True,(19,12,16,14),7,page)
            if name=='色彩':
                controls=box(gap=6)
                use=btn('套用 DP1 Merrill',role='primary',fn=lambda:self.colorRequest.emit(True))
                use.setToolTip('匹配色彩并启用实测影调，切到第 7 步。保留其他处理参数。')
                controls.addWidget(use,1)
                controls.addWidget(btn('恢复原色',role='plain',fn=lambda:self.colorRequest.emit(False)))
                q.addLayout(controls)
                self.match_label=lab('','secondary');self.match_label.setWordWrap(True);q.addWidget(self.match_label)
                q.addWidget(bar(False))
            for key in keys.split():
                entry=Param(key);q.addWidget(entry)
                entry.edited.connect(self.edited);entry.resetRequested.connect(self.resetRequested)
                self.entries[key]=entry
            q.addSpacing(2);q.addWidget(bar(False));q.addSpacing(1)
            note=lab(NOTES[i],'muted');note.setWordWrap(True);q.addWidget(note);q.addStretch()
            self.notes.append(note)
        self.tabs.button(0).setChecked(True);self.tabs.idClicked.connect(self.stack.setCurrentIndex)
        layout.addWidget(bar(False));layout.addWidget(self.stack,1)
        self.x3check=QCheckBox('使用匹配的 DP1M 平场与增益')
        self.x3check.setToolTip('仅在 ISO、光圈、对焦距离与白平衡匹配时使用。更改会重新读取 X3F。')
        self.stack.widget(list(GROUPS).index('三层')).widget().layout().insertWidget(0,self.x3check)
        self.x3check.hide()
        self.filmNotice=lab('','hint');self.filmNotice.setWordWrap(True)
        self.filmNotice.setContentsMargins(18,4,16,10);self.filmNotice.hide()
        layout.addWidget(self.filmNotice)
    def sync(self,c,meta):
        xs=bool(meta and meta['decode']=='camf')
        self.x3check.setVisible(xs);self.x3check.blockSignals(True)
        self.x3check.setChecked(not c['no_camf_profile']);self.x3check.blockSignals(False)
        self.decode.setEnabled(not xs)
        if xs:
            if self.decode.findData('camf')<0:self.decode.addItem('CAMF  原生三层','camf')
            self.decode.choose('camf')
        else:
            if self.decode.findData('camf')>=0:self.decode.removeItem(self.decode.findData('camf'))
            self.decode.choose(c['decode'])
        self.preset.choose(c['preset'])
        name=PRESETS[c['preset']];changed=c['settings']!=pp.settings(c['preset'])
        for i,k in enumerate(PRESETS):self.preset.setItemText(i,PRESETS[k]+('  ·  已修改' if changed and k==c['preset'] else ''))
        for k,w in self.entries.items():w.assign(c['settings'][k])
        self.entries['direction'].setEnabled(c['decode']=='wgpu' and not xs)
        for k in ('layer_matrix','layer_scale'):self.entries[k].setEnabled(not xs)
        self.entries['spp_color'].setEnabled(not xs)
        self.entries['filter_mix'].setEnabled(c['settings']['filter_mode']!=0)
        tag=color.identity(meta) if meta else ''
        tip=('原生三层直接使用 SPP 影调，跳过跨机身映射。' if xs else
             '5D II → DP1 Merrill    ·    同一标靶实拍标定' if tag=='5DII measured pair' else
             '通用近似    ·    其他机型未经单独标定' if meta else '使用 DP1 Merrill 实拍色卡与 SPP 6.10 影调')
        if meta and not xs:
            tip+='\n'+meta['calibration']+'  ·  '+('三通道线性 DNG' if not meta.get('converted_rgb') else f"{meta['input_planes']} 通道转三通道")
        self.match_label.setText(tip)
        limited=c['stage']!='final'
        info=('正在查看第 '+str(STAGES.index(c['stage'])+1)+' 步，仅显示此前生效的参数。') if limited else ''
        if c['settings']['blend']==0:info='混合量为 0，当前旁路处理效果。'
        self.filmNotice.setText(info);self.filmNotice.setVisible(bool(info))
    def resizeEvent(self,e):
        self.hist.setFixedHeight(94 if self.height()>=790 else (70 if self.height()>=705 else 54))
        super().resizeEvent(e)

def new_output(source):
    stem=source.stem+'.JTF'
    parent=source.parent if source.drive.upper() in ('E:','F:') else ROOT/'edits'
    for i in range(10000):
        candidate=parent/(stem+(f'-{i:02d}' if i else '')+'.dng')
        if not any(candidate.with_suffix(ext).exists() for ext in ['.dng','.jpg','.tif','.jtf.json']):return candidate
    raise ValueError('请另选输出文件夹')
class Export(QDialog):
    def __init__(self,parent,src,c,dims):
        super().__init__(parent);self.setWindowTitle('导出线性 DNG');self.setFixedWidth(566)
        main=box(True,(24,20,24,24),14,self)
        main.addWidget(lab('导出线性 DNG','headline'))
        main.addWidget(lab('16 位三通道   ·   '+dims+'   ·   原生像素间距','secondary'))
        main.addWidget(bar(False))
        self.stage=Select({k:str(i+1).zfill(2)+'    '+STAGE_LABELS[i] for i,k in enumerate(STAGES)})
        self.stage.choose(c['stage'])
        self.comp=Select({False:'无损 JPEG 压缩',True:'不压缩'})
        self.preview=Select({'standard':'标准尺寸','full':'完整尺寸','none':'不嵌入 JPEG'})
        for key,wid in [('导出节点',self.stage),('RAW 主图',self.comp),('内嵌预览',self.preview)]:
            row=box(gap=16);main.addLayout(row);l=lab(key);l.setFixedWidth(94);row.addWidget(l);row.addWidget(wid)
        self.jpeg=QCheckBox('同时另存 ADC 预览 JPEG');main.addWidget(self.jpeg)
        self.tiff=QCheckBox('同时保存界面显色的 16 位 sRGB TIFF')
        self.tiff.setChecked(False)
        main.addWidget(self.tiff)
        self.report=QCheckBox('同时保存参数与核验记录 JSON');main.addWidget(self.report)
        self.preview.currentIndexChanged.connect(self.adjust)
        main.addWidget(lab('存储位置','secondary'))
        self.dest=QLineEdit(str(new_output(src)));self.dest.setMinimumHeight(35);self.dest.setCursorPosition(len(self.dest.text()))
        row=box(gap=8);row.addWidget(self.dest);row.addWidget(btn('选择…',role='plain',fn=self.browse));main.addLayout(row)
        tip=lab('默认只保存三通道 DNG。第 7 步写入所选色彩与影调。其他软件可能再叠加自身曲线。','muted')
        tip.setWordWrap(True);main.addWidget(tip)
        self.warning=lab('','hint');self.warning.setWordWrap(True);self.warning.hide();main.addWidget(self.warning)
        actions=box(gap=12);actions.addStretch()
        actions.addWidget(btn('取消',fn=self.reject))
        self.save=btn('  开始导出','export',role='primary',fn=self.confirm)
        self.save.setDefault(True);actions.addWidget(self.save);main.addLayout(actions)
    def adjust(self):
        enabled=self.preview.currentData()!='none'
        self.jpeg.setEnabled(enabled)
        if not enabled:self.jpeg.setChecked(False)
    def browse(self):
        name,_=QFileDialog.getSaveFileName(self,'另存为线性 DNG',self.dest.text(),'线性 DNG (*.dng)',options=QFileDialog.DontConfirmOverwrite)
        if name:self.dest.setText(name)
    def confirm(self):
        try:
            text=self.dest.text().strip().strip('"')
            if not text:raise ValueError('请选择存储位置')
            p=jtf.local(text)
            if not p.suffix:p=p.with_suffix('.dng')
            if p.suffix.lower()!='.dng':raise ValueError('文件扩展名须为 .dng')
            jtf.targets(p,type('Opt',(),dict(jpeg=self.jpeg.isChecked(),tiff=self.tiff.isChecked(),report=self.report.isChecked())))
            self.result_data=dict(dest=p,preview=self.preview.currentData(),jpeg=self.jpeg.isChecked(),tiff=self.tiff.isChecked(),report=self.report.isChecked(),uncompressed=self.comp.currentData())
            self.accept()
        except Exception as exc:self.warning.setText(str(exc));self.warning.show();self.adjustSize()
