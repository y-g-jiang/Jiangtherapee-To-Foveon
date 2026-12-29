"""Render the measured color-check results as a white-background figure."""
import os,sys,json
from pathlib import Path
root=Path(__file__).resolve().parent
assert root.drive.upper() in ('E:','F:')
sys.path.insert(0,str(root/'qt_runtime'));os.environ['QT_QPA_PLATFORM']='offscreen'
from ui_style import *
import numpy as np
app=QApplication([]);theme(app)
data=json.loads((root/'verification/color-transfer.json').read_text(encoding='utf8'))
rgb=data['display']['mean_rgb']
ink='#182839';gray='#4c5b69';line='#d7dde2';accent='#ac4324'
im=QImage(1860,1020,QImage.Format_RGB32)
im.fill(Qt.white)
p=QPainter(im);p.setRenderHint(QPainter.Antialiasing)
def text(x,y,w,h,label,size,weight=False,fg=ink,align=Qt.AlignLeft):
    p.setPen(QColor(fg));p.setFont(font(size,weight))
    p.drawText(QRectF(x,y,w,h),align|Qt.AlignVCenter,label)
def rule(y):
    p.fillRect(60,y,1740,2,QColor(line))
text(60,32,1780,70,'5D II 经过仿 SPP 处理，色卡几乎没变',47,True)
text(60,110,1750,39,'18 块彩色样本逐块匹配亮度。前两组取自同一张佳能 CR2，第三组取自适马官方显影。',26,False,gray)
rule(175)
weights=np.array([.2126729,.7151522,.0721750])
y=np.array(rgb['original'][:18])@weights
for i,(key,name,title) in enumerate([('original','佳能 5D II','ADC 线性解码'),('final','佳能 5D II','Jiangtherapee 标准预设'),('spp','适马 DP1 Merrill','SIGMA Photo Pro 6.10  ·  锐度 0')]):
    x=60+i*600
    text(x,196,538,46,name,30,True)
    text(x,243,540,34,title,23,False,gray)
    a=np.array(rgb[key][:18]);a=np.clip(a*(y/(a@weights))[:,None],0,1)
    swatch=np.rint(255*np.where(a<=.0031308,12.92*a,1.055*a**(1/2.4)-.055)).astype(int)
    for j,c in enumerate(swatch):
        p.fillRect(x+(j%6)*91,302+(j//6)*80,84,73,QColor(*map(int,c)))
rule(570)
de=data['display']
cols=[('佳能处理前后',de['vs_raw_18']['mean']),('处理前与适马相比',de['spp']['original']['mean']),('处理后与适马相比',de['spp']['final']['mean'])]
for i,(head,val) in enumerate(cols):
    x=60+i*600
    text(x,599,534,37,head,24,True)
    text(x,639,530,77,f'{val:.3f}',52,True,accent if i==0 else ink)
    text(x+172,658,300,48,'平均色差  ΔE₀₀',23,False,gray)
rule(744)
d=data['engraving']
text(60,771,1740,50,'版画里的局部颜色变化更大',32,True)
text(60,827,1740,44,f"佳能同一块 143 × 137 像素的版画逐像素对齐亮度，处理前后色差中位数为 {d['p50']:.2f}，95 分位为 {d['p95']:.2f}。",26)
text(60,895,1740,40,'色卡按各块中心区域的线性 RGB 均值计算。版画按像素计算，能看出降彩噪和边缘处理造成的变化。',23,False,gray)
text(60,941,1740,40,'按 sRGB 显示范围限幅，统一到佳能原片亮度，再转为 D65 色度下的 Lab。跨相机差异也受拍摄条件和显影曲线影响。',22,False,gray)
p.end()
assert im.save(str(root/'verification/color-comparison.png'))
