"""Calibrate a smooth color response from the measured pair. Only run to rebuild the local reference profile."""
import json,hashlib
from pathlib import Path
import numpy as np
from skimage.color import xyz2lab,deltaE_ciede2000
from check_color import XYZ
ROOT=Path(__file__).resolve().parent
LUT=Path('E:/Workspaces/Sony-PixelShift-20261229/spp/binary/run/curves.npz')
def basis(x):
    a,b=((x[:,[0,2]]-x[:,1:2])/np.maximum(x.sum(1,keepdims=True),1e-8)).T
    return np.stack((a*0+1,a,b,a*a,a*b,b*b,a**3,a*a*b,a*b*b,b**3),axis=1)
def fit(x,y):
    f=basis(x);reg=[1.e-6,1.e-5,1.e-5]+[.01]*7
    return np.linalg.solve(f.T@f+np.diag(reg),f.T@(y/x.sum(1,keepdims=True)))
def quality(candidate,target):
    lab=lambda x:xyz2lab(np.clip(x,0,1)@XYZ.T)
    a=deltaE_ciede2000(lab(candidate),lab(target))
    normalized=candidate*((target@XYZ[1])/(candidate@XYZ[1]))[:,None]
    b=deltaE_ciede2000(lab(normalized),lab(target))
    return dict(mean_24=float(a.mean()),mean_18=float(a[:18].mean()),median_18=float(np.median(a[:18])),mean_6_gray=float(a[18:].mean()),max_24=float(a.max()),equal_y_mean_18=float(b[:18].mean()),per_patch=a.tolist())
def run():
    assert ROOT.drive.upper() in ('E:','F:')
    record=json.loads((ROOT/'verification/color-transfer.json').read_text(encoding='utf8'))
    x=np.clip(np.array(record['linear']['mean_rgb']['final']),0,None)
    target=np.array(record['linear']['mean_rgb']['spp'])
    with np.load(LUT) as data:tone=data['tone'][0,:4096].astype(np.uint16)
    xx=np.linspace(0,1,4096)
    map_tone=lambda a:np.interp(a,xx,tone.astype(float)/65535)
    y=np.interp(target,tone.astype(float)/65535,xx)
    coeff=fit(x,y)
    pred=basis(x)@coeff*x.sum(1,keepdims=True)
    exposure=np.median((y[18:]@XYZ[1])/(x[18:]@XYZ[1]))
    hold=[]
    for i in range(24):
        mask=np.arange(24)!=i
        hold.append(basis(x)[i]@fit(x[mask],y[mask])*x[i].sum())
    p=ROOT/'dp1m_color.npz'
    np.savez_compressed(p,coeff=coeff.astype('f4'),curve=tone,gain=exposure)
    report=dict(source=str(record['source']),reference=str(record['official']),curve_file=str(LUT),curve_length=4096,
        profile_sha256=hashlib.sha256(p.read_bytes()).hexdigest(),base_gain=exposure,
        method='One photo pair. Inverse measured standard tone, ridge fit on ten chromaticity terms, independent matched luminance and chromaticity sliders. Internal leave-one-patch-out diagnostic, not a second scene.',
        baseline=quality(x,target),tone=quality(map_tone(x*exposure),target),profile=quality(map_tone(pred),target),
        leave_one_out=quality(map_tone(np.array(hold)),target))
    (ROOT/'verification/profile-fit.json').write_text(json.dumps(report,indent=2),encoding='utf8')
    for n in ['baseline','tone','profile','leave_one_out']:print(n,report[n]['mean_18'],report[n]['equal_y_mean_18'])
    print('gain',exposure,'coeff',coeff)
if __name__=='__main__':run()
