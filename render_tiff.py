"""Display-referred 16-bit proof of the processed DNG, with no additional ADC rendering."""
import numpy as np
import tifffile as tf
from PIL import ImageCms
def write(path,out,m):
    ox,oy,w,h=map(round,m['crop_xywh'])
    matrix=np.array(m['matrix'],'f4').T
    bl=np.array(m['output_black'],'f4')
    span=np.array(m['output_white'],'f4')-bl
    profile=ImageCms.ImageCmsProfile(ImageCms.createProfile('sRGB')).tobytes()
    image=tf.memmap(path,shape=(h,w,3),dtype='uint16',photometric='rgb',metadata=None,
             iccprofile=profile,software='Jiangtherapee To Foveon 1.2',
             extratags=[(274,3,1,int(m['orientation']),False)])
    try:
        for i in range(0,h,128):
            a=out[oy+i:oy+min(i+128,h),ox:ox+w]
            x=np.clip(((a.astype('f4')-bl)/span)@matrix,0,1)
            enc=np.where(x<=.0031308,12.92*x,1.055*x**(1/2.4)-.055)
            image[i:i+128]=np.rint(enc*65535).astype('u2')
        image.flush()
    finally:
        del image
    with tf.TiffFile(path) as f:
        page=f.pages[0]
        if page.shape!=(h,w,3) or page.dtype!=np.uint16 or 34675 not in page.tags:raise ValueError('TIFF 校验失败')
