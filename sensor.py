"""Independent Merrill signal conditioning based on public X3F conventions, specific to DP1M."""
from merrill import read_x3f
from pathlib import Path
import cv2, numpy as np, json
cv2.setNumThreads(4)

def gains(m,p):
    # Interpolate the two focus endpoints in thin-lens image distance, and aperture in 1/N.
    f=float(p['FLENGTH']); distance=float(m['ObjectDistance'][0])*10
    assert int(m['LensInformation'][0])==1003 and f==19
    near=np.clip((200-f)/(distance-f),0,1)
    stops=m['SpatialGain_Fstop']
    aperture=m['CaptureAperture'][0]
    c=np.clip(np.searchsorted(stops,aperture),1,len(stops)-1)
    b=np.clip((1/stops[c-1]-1/aperture)/(1/stops[c-1]-1/stops[c]),0,1)
    for color in 'RGB':
        tab=0
        for stop,u in [(c-1,1-b),(c,b)]:
            for focus,v in [('MOD',near),('INF',1-near)]:
                spec=m['SpatialGainsProps_%d_%s'%(stop,focus)]
                packed=m[spec['GainsTable'+color]]
                # The first matrix dimension is stored vertically for this gain table.
                grid=packed.ravel().reshape(packed.shape[::-1]).astype('f')
                tab+=u*v*(float(spec['MinGains'+color])+float(spec['Delta'+color])*grid)
        yield np.float32(tab)
def calibration(raw,m,p):
    x0,y0,x1,y1=map(int,m['ActiveImageArea'])
    assert (x0,y0,x1,y1)==(64,36,4767,3171)
    shadows=[]
    for name in ['DarkShieldTop','DarkShieldBottom']:
        x,y,X,Y=map(int,m[name]);shadows.append(raw[y:Y+1,x:X+1].reshape(-1,3))
    paired=np.concatenate(shadows)
    black=np.median(paired,axis=0).astype('f')
    side=m['DarkShieldColRange'].astype(int)
    R=raw[:,side[1,0]:side[1,1]+1,:]
    L=raw[:,side[0,0]:side[0,1]+1,:]
    pooled=np.concatenate([paired,R.reshape(-1,3),L.reshape(-1,3)]).mean(0)
    diag={}
    diag['dark_horizontal_median']=black.tolist();diag['dark_combined_mean']=pooled.tolist()
    diag['dark_right_10col_means']=[R[:,i:i+10].mean((0,1)).tolist() for i in range(0,R.shape[1],10)]
    diag['lin_lut_applied']=int(m['LinLUTsApplied'][0])
    diag['rowcol_already_applied']=int(m['RowColNoiseReductionApplied'][0])
    diag['camera_wb']=p['WB_DESC'];diag['capture_comp']=p['EXPCOMP'];diag['capture_sharp']=p['SHARP_DESC']
    wb=m[p['WB_DESC']+'WBGain']*m['SensorAdjustmentGainFact']*m['TempGainFact']*m['FNumberGainFact']
    diag['wb_product']=wb.tolist();diag['color_matrix']=m[p['WB_DESC']+'CCMatrix'].tolist()
    image=raw[y0:y1+1,x0:x1+1].copy()
    h,w=image.shape[:2]
    # Only use listed pixels which are also isolated outliers. Preserve edges.
    marks=np.zeros((h,w),bool)
    for k in ('BadPixelsF20','Jpeg_BadClusters'):
        iy,ix=m[k][:,:2].astype(int).T; iy-=y0;ix-=x0
        ok=(iy>=1)&(ix>=1)&(iy<h-1)&(ix<w-1)
        marks[iy[ok],ix[ok]]=1
    y,x=np.nonzero(marks)
    hood=np.array([image[y+dy,x+dx] for dy,dx in [(0,1),(0,-1),(-1,0),(1,0),(-1,-1),(-1,1),(1,-1),(1,1)]],dtype='f')
    med=np.median(hood,0)
    mask=(abs(image[y,x].astype('f')-med)>np.maximum(6+1.9*np.sqrt(med),4*np.median(abs(hood-med),0)))
    image[y,x]=np.where(mask,med,image[y,x]).astype('u2')
    diag['listed_active']=len(x);diag['repaired_samples']=int(mask.sum())
    signal=image.astype('f')-black
    del image
    for i,grid in enumerate(gains(m,p)):
        my=np.linspace(0,grid.shape[0]-1,h,dtype='f')[:,None]
        mx=np.linspace(0,grid.shape[1]-1,w,dtype='f')[None,:]
        ga=cv2.remap(grid,np.broadcast_to(mx,(h,w)),np.broadcast_to(my,(h,w)),cv2.INTER_LINEAR)
        signal[:,:,i]*=ga*wb[i]/(2**int(m['ImageDepth'][0])-1)
        diag['gain_'+str(i)]=[float(ga.min()),float(ga.max())]
    return signal,diag

def open_merrill(path):
    raw,m,p,meta=read_x3f(path)
    return calibration(raw,m,p)
if __name__=='__main__':
    import sys
    sig,diag=open_merrill(sys.argv[1]);print(diag)
    for x in [1973,2120,2269,2417,2566,2714]:
        print(np.median(sig[870:915,x-24:x+24],axis=(0,1)))
    Path('calibration.json').write_text(json.dumps(diag,indent=2))
