'use strict';
// Adobe DNG Converter 18.7 Windows x64, pinned by SHA-256 in the host.
const adc = Process.getModuleByName('Adobe DNG Converter.exe');
if (adc.size !== 239153152 || Process.arch !== 'x64') throw Error('Wrong ADC build');
// Isolate Camera Raw logs and profile directories in this worker only.
const shell=Process.getModuleByName('shell32.dll');
for (const symbol of ['SHGetFolderPathW','SHGetSpecialFolderPathW','SHGetSpecialFolderPathA']) {
  const special=symbol.includes('Special');
  Interceptor.attach(shell.getExportByName(symbol),{
    onEnter(args) {
      const id=args[special ? 2 : 1].toUInt32() & 255;
      const dir=FOLDERS[id];
      if (dir) {
        this.dir=dir;
        this.output=args[special ? 1 : 4];
      }
    },
    onLeave(rc) {
      if (!this.dir || this.output.isNull() || this.dir.length>=250) return;
      if ((special && rc.toInt32()!==0) || (!special && rc.toInt32()===0)) {
        if (symbol.endsWith('W')) this.output.writeUtf16String(this.dir);
        else this.output.writeAnsiString(this.dir);
      }
    }
  });
}
const dispatch = adc.base.add(0xef63b0);
const one = new NativeFunction(dispatch, 'uint8', ['pointer','pointer'],{exceptions:'propagate'});
const options = new Set(['-p0','-p1','-p2','-u','-c','-l']);
let live=false;
Interceptor.attach(dispatch, {
  onEnter(args) {
    if (live) return;
    const parameter = args[1].readUtf8String();
    if (parameter === OUT_DIR) this.converter=args[0];
  },
  onLeave(ok) {
    if (!this.converter || live || !(ok.toUInt32()&255)) return;
    live=true;
    const state=this.converter;
    const thread=Process.getCurrentThreadId();
    send({event:'ready',pid:Process.id,thread});
    for (;;) {
      let item=null;
      recv('convert', msg=>{item=msg.payload;}).wait();
      if (!item || item.stop) break;
      let step="file";
      try {
        const file=item.file;
        if (!/^[A-Za-z]:\\/.test(file) || file.includes('\0')) throw Error('Expected a local RAW path');
        for (const name of item.options) {
          step=name;
          if (!options.has(name) || !one(state,Memory.allocUtf8String(name))) throw Error('Invalid ADC setting');
        }
        const path=Memory.allocUtf8String(file);
        step="dispatch";
        const result=one(state,path);
        send({event:'result',result,pid:Process.id,thread,seq:item.seq});
      } catch(e) {
        send({event:'error',reason:String(e),step,stack:e.stack});
        break;
      }
    }
    send({event:'stopping'});
  }
});
