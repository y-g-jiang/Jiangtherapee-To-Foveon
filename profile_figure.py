"""Draw the validation figure using only the three decoded outputs and measured patch averages."""
import sys,os,json
from pathlib import Path
import numpy as np
root=Path(__file__).resolve().parent
assert root.drive.upper() in ('E:','F:')
sys.path.insert(0,str(root/'qt_runtime'));os.environ['QT_QPA_PLATFORM']='offscreen'
from ui_style import *
from desktop_core import as_image
from check_color import read,values,SPP,XYZ,tf
app=QApplication([]);theme(app)
d=json.loads((root/'verification/color-validation.json').read_text(encoding='utf8'))
ink='#182839';gray='#465666';line='#d7dde2';accent='#b74825'
im=QImage(2016,1400,QImage.Format_RGB32);im.fill(Qt.white)
def encode(c):
    c=np.clip(c,0,1)
    return np.rint(255*np.where(c<=.0031308,12.92*c,1.055*c**(1/2.4)-.055)).astype('u1')
def wheel(i):
    if i==2:
        a=tf.memmap(SPP,mode='r');x,y,r=3140,546,262
        data=np.rint(a[y-r:y+r,x-r:x+r]/257.).astype('u1')
    else:
        a,m=read(['5DII_Merrill','5DII_DP1M_Color'][i]);x,y,r=3754+10,658+5,310
        data=encode(values(a[y-r:y+r,x-r:x+r],m['source']))
    return as_image(data)
def text(x,y,w,h,label,size,weight=False,fg=ink,center=False):
    p.setPen(QColor(fg));p.setFont(font(size,weight))
    p.drawText(QRectF(x,y,w,h),(Qt.AlignHCenter if center else Qt.AlignLeft)|Qt.AlignVCenter,label)
def rule(y):p.fillRect(62,y,1892,2,QColor(line))
with QPainter(im) as p:
    p.setRenderHints(QPainter.Antialiasing|QPainter.SmoothPixmapTransform)
    text(62,25,1900,75,'5D II 能把颜色还原得多接近 DP1 Merrill？',48,True)
    text(62,106,1900,46,'用 24 个色块校准，在同张标靶的另一处色轮检验。照片保留各自亮度，下方色块逐块对齐亮度。',28,False,gray)
    rule(176)
    before=np.array(d['actual_linear_colors']['before'])[:18]
    for j,(key,h1,h2) in enumerate([('before','佳能 5D II','保留原色'),('after','佳能 5D II','开启 DP1 Merrill 色彩和影调'),('target','适马 DP1 Merrill','官方 SPP 6.10  ·  锐度 0')]):
        left=62+j*644
        text(left,199,602,46,h1,32,True)
        text(left,250,602,43,h2,25,False,accent if j==1 else gray)
        p.drawImage(QRectF(left,309,602,602),wheel(j))
        vals=np.array(d['actual_linear_colors'][key])[:18]
        rgb=encode(vals*((before@XYZ[1])/(vals@XYZ[1]))[:,None])
        for n,c in enumerate(rgb):p.fillRect(left+101*(n%6),929+39*(n//6),96,34,QColor(*map(int,c)))
    rule(1085)
    for i,(key,label) in enumerate([('card_18','参与校准的 18 个彩色块'),('wheel_36','未参与校准的 36 个色轮取样点')]):
        l=62+954*i
        text(l,1113,900,44,label,27,True)
        a,b=[d[key][k]['mean'] for k in ['before','after']]
        text(l,1162,480,80,f'{a:.2f}   →   {b:.2f}',51,True,accent)
        text(l+405,1182,500,53,'平均色差 ΔE₀₀',27,False,gray)
    text(62,1285,1892,42,'以官方成片为参照，逐点匹配开启前 5D II 的亮度，再计算 CIEDE2000。数值越小，颜色越接近。',24,False,gray)
    text(62,1330,1892,42,'数据来自同一组实拍。色轮覆盖三圈，每圈取 12 个颜色。换光源、镜头、机身后的表现尚未验证。',24,False,gray)
assert im.save(str(root/'verification/color-match.png'))
