const m=Process.getModuleByName('Adobe DNG Converter.exe'), base=m.base;
send([m.name,m.path,m.size]);
if (m.name.toLowerCase()!=='adobe dng converter.exe') throw Error('wrong app');
const seen=new Set(),files=new Set();
Interceptor.attach(base.add(0xef63b0),{onEnter(a){
  send(['param',this.threadId,Array.from(new Uint8Array(a[1].readByteArray(12)))]);
}});
Interceptor.attach(base.add(0x12ef530),{onEnter(a){
  send(['job',this.threadId]);},onLeave(r){send(['status',r.toInt32()&255]);}});
function stack(ctx) {
  return Thread.backtrace(ctx,Backtracer.ACCURATE,{limit:36}).filter(p=>p.compare(base)>=0 && p.compare(base.add(m.size))<0).map(a=>a.sub(base).toString());
}
Interceptor.attach(Process.getModuleByName('kernelbase.dll').getExportByName('CreateFileW'),{
  onEnter(a) {
    let n;try {n=a[0].readUtf16String();} catch {return;}
    if(!n)return;
    if(/CameraRaw\\|Adobe DNG Converter\\/i.test(n) && files.size<25 && !files.has(n)){
      files.add(n);send(['dependency',n.split('\\').slice(-2).join('/')]);
    }
    if(!/2614_P2630831|jsr-adc-probe-.*converted.*\.(dng|tmp)/i.test(n))return;
    const s=stack(this.context),kind=n.slice(-4);
    if(!seen.has(kind+s) && seen.size<16){seen.add(kind+s);send([kind,this.threadId,s]);}
  }
});
