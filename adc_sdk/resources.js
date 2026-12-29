const usedFiles=new Set();
for (const api of ['NtOpenFile','NtCreateFile']) {
  Interceptor.attach(Process.getModuleByName('ntdll.dll').getExportByName(api),{
    onEnter(args) {
      try {
        let str=args[2].add(16).readPointer();
        const path=str.add(8).readPointer().readUtf16String(str.readU16()/2);
        if (path && /\\Adobe\\|\\CameraRaw\\|\.dcp$|\.lcp$|\.dat$|adobe_c2pa\.dll$/i.test(path)) this.path=path;
      } catch {}
    },
    onLeave(status) {
      if (this.path && status.toInt32()>=0 && usedFiles.size<128 && !usedFiles.has(this.path)){
        usedFiles.add(this.path);
        send({event:'resource',path:this.path});
      }
    }
  });
}
