"""DP1 Merrill TRUE + CAMF type 4. Format reference Kalpanika/x3f (X3F-LICENSE.txt).
The decoder is independent of SPP, LibRaw and any rendered image.
"""
from pathlib import Path
import struct,hashlib,json
import numpy as np
from numba import njit
from concurrent.futures import ThreadPoolExecutor
def parse(fmt,data,offset=0): return struct.unpack_from('<'+fmt,data,offset)
def u32(data,i):return parse('I',data,i)[0]
def alphabet(data,idx):
    table=np.full((256,2),-1,np.int32)
    for k in range(17):
        size,prefix=data[idx:idx+2];idx+=2
        if not size:return table,idx
        assert 1<=size<=8 and k<=15
        count=256>>size
        start=prefix& ~(count-1)
        assert np.all(table[start:start+count]==-1)
        table[start:start+count]=[size,k]
    raise ValueError('Invalid prefix table')
@njit(nogil=True,cache=True)
def decode(src,tab,seed,h,w,total):
    dst=np.zeros(h*w,dtype=np.uint16)
    offset=0
    for j in range(total):
        i=offset>>3
        if i+3>=len(src):raise ValueError('Short input')
        buf=(int(src[i])<<24)|(int(src[i+1])<<16)|(int(src[i+2])<<8)|int(src[i+3])
        shift=32-(offset&7)
        ind=(buf>>(shift-8))&255
        size=tab[ind,0]
        if size<0:raise ValueError('Bad prefix')
        bits=tab[ind,1];offset+=size+bits
        diff=(buf>>(shift-size-bits))&((1<<bits)-1)
        if bits>0 and diff < (1<<(bits-1)):diff+=1-(1<<bits)
        pred=seed
        if j%w>=2:pred=dst[j-2]
        elif j>=2*w:pred=dst[j-2*w]
        dst[j]=(pred+diff)&65535
    if offset>8*(len(src)-5):raise ValueError('Overrun')
    return dst.reshape(h,w)
def bits(data):return np.frombuffer(data+b'\0'*5,dtype=np.uint8)
def planes(sec):
    kind,mode,w,h=parse('4I',sec,8)
    assert (kind,mode)==(1,30) and (w,h)==(4928,3264)
    seeds=parse('3H',sec,28)
    code,p=alphabet(sec,36)
    lengths=parse('3I',sec,p);p+=12
    with ThreadPoolExecutor(3) as pool:
        tasks=[]
        for size,seed in zip(lengths,seeds):
            assert p+size<=len(sec)
            tasks.append(pool.submit(decode,bits(sec[p:p+size]),code,seed,h,w,h*w))
            p+=((size+15)//16)*16
        return np.stack([job.result() for job in tasks],2)
def cstring(b,start):
    return b[start:].split(b'\0',1)[0].decode('latin1')
def camf(sec):
    kind,n,bias,cols,rows=parse('5I',sec,8)
    assert kind==4 and 0<n<=cols*rows*3//2 and cols*rows<20000000
    code,_=alphabet(sec,28)
    size=u32(sec,56)
    count=(n*2+2)//3
    v=decode(bits(sec[60:60+size]),code,bias,rows,cols,count).reshape(-1,2)
    a,b=v.T
    payload=np.stack((a>>4,((a&15)<<4)|(b>>8),b&255),1).astype('u1').tobytes()[:n]
    cursor=0;result={};catalog=[]
    while cursor+20<=n:
        key,version,length,namepos,content=parse('4s4I',payload,cursor)
        if not key.startswith(b'CMb'):break
        assert 20<=length<=n-cursor
        record=payload[cursor:cursor+length];cursor+=length
        name=cstring(record,namepos)
        if key==b'CMbM':
            t,rank,pos=parse('3I',record,content)
            shape=tuple(u32(record,content+12+i*12) for i in range(rank))[::-1]
            dt={0:'<i2',1:'<u4',2:'<u4',3:'<f4',5:'u1',6:'<u2'}[t]
            val=np.frombuffer(record,dtype=dt,offset=pos,count=int(np.prod(shape))).reshape(shape)
        elif key==b'CMbP':
            nval,base=parse('2I',record,content)
            val={cstring(record,base+i):cstring(record,base+j) for i,j in (parse('II',record,content+8+8*k) for k in range(nval))}
        else:val=cstring(record,content+4)
        result[name]=val;catalog.append((name,key.decode(),length))
    return result,catalog
def read_x3f(file,load=True):
    data=Path(file).read_bytes()
    assert data[:4]==b'FOVb' and len(data)<256_000_000
    p=u32(data,len(data)-4)
    assert data[p:p+4]==b'SECd'
    index=[];raw=None
    for i in range(u32(data,p+8)):
        a,n,typ=parse('II4s',data,p+12+i*12)
        assert 0<=a and a+n<=p
        entry=data[a:a+n]
        index.append([typ.decode(),a,n])
        if typ==b'CAMF':m,cat=camf(entry)
        if typ==b'IMA2' and u32(entry,8)==1 and load:raw=planes(entry)
        if typ==b'PROP':
            count=u32(entry,8);txt=entry[24+count*8:].decode('utf-16le')
            val=lambda pos:txt[pos:].split('\0',1)[0]
            prop={val(i):val(j) for i,j in (parse('II',entry,24+k*8) for k in range(count))}
    return raw,m,prop,dict(imageid=data[8:24].hex().upper(),sections=index,records=cat)
if __name__=='__main__':
    import sys,rawpy
    file=Path(sys.argv[1]);raw,m,prop,report=read_x3f(file)
    print(raw.shape,len(m),len(report['records']),prop['CAMMODEL'],prop['WB_DESC'])
    with rawpy.imread(str(file)) as r:
        report.update(samples=raw.size,raw_mismatch=int(np.count_nonzero(raw!=r.raw_image)),raw_digest=hashlib.sha256(raw.tobytes()).hexdigest())
        print('unequal to LibRaw',report['raw_mismatch'],raw.min(),raw.max())
    print([(k,m[k].tolist()) for k in ['KeepImageArea','ActiveImageArea','DarkShieldColRange','DarkShieldTop','DarkShieldBottom','CustomWBGain','AutoWBGain']])
    report['matrices']={k:dict(shape=v.shape,dtype=str(v.dtype),sha256=hashlib.sha256(v.tobytes()).hexdigest()) for k,v in m.items() if isinstance(v,np.ndarray)}
    Path('input_audit.json').write_text(json.dumps(report,indent=1),encoding='utf8')
