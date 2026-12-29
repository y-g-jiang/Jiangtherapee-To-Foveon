"""Qt integration tests. Does not take window focus or touch original files."""
import os,sys,tempfile,time,hashlib,json
from pathlib import Path
os.environ['QT_QPA_PLATFORM']='offscreen'
from studio import *
from PySide6.QtTest import QTest
from PySide6.QtCore import QPoint
import raw_io
from desktop_core import rgb

def exercise(app,w,report):
    out=jtf.local(ROOT/'verification')
    samples=w.samples
    assert len(samples)==2
    def wait(condition,timeout=65):
        started=time.monotonic()
        while not condition():
            app.processEvents()
            if w.notice.isVisible() and not w.saved_path:raise ValueError(w.notice_msg.text())
            if time.monotonic()-started>timeout:raise TimeoutError(w.speeds.text())
            time.sleep(.008)
        app.processEvents()
    def shot(name):
        app.processEvents()
        assert w.grab().save(str(out/(name+'.png')))
    def ready():
        return not w.rendering and not w.busy and w.thumbs[0].im is not None
    def check(name):
        path=ROOT/'examples'/(name+'.dng')
        info=json.loads(path.with_suffix('.jtf.json').read_text(encoding='utf8'))
        assert w.config['settings']==pp.settings(info['config']['preset'],info['config']['settings'])
        with raw_io.tf.TiffFile(path) as t:arr=raw_io.sh.rawpage(t).asarray(maxworkers=3)
        assert hashlib.sha256(arr).hexdigest()==info['result']['pixel_sha256']
        m=info['source'];x,y,cw,ch=map(round,m['crop_xywh'])
        view=rgb(arr[y:y+ch,x:x+cw],m)
        image=w.canvas.after
        assert (image.width(),image.height())==(cw,ch)
        seen=np.frombuffer(image.constBits(),np.uint8).reshape(ch,image.bytesPerLine())[:,:cw*3].reshape(ch,cw,3)
        delta=np.maximum(seen,view)-np.minimum(seen,view)
        record=dict(size=[cw,ch],display_max=int(delta.max()),display_different=int(np.count_nonzero(delta)),
            display_samples=int(delta.size),source_pixel_sha256=info['result']['pixel_sha256'],
            device=w.worker.engine.name,preview=w.speeds.toolTip())
        report[name]=record
        print(name,record,flush=True)
        assert delta.max()<=1
        for i in range(7):assert not w.thumbs[i].im.isNull()
    def export(name):
        with tempfile.TemporaryDirectory(dir=out,prefix='qt-roundtrip-') as td:
            dest=Path(td)/'界面导出.dng'
            d=Export(w,w.source,w.config,w.panel.dims.text())
            assert not any(b.isChecked() for b in (d.report,d.jpeg,d.tiff))
            if name=='5DII_DP1M_Color':
                assert 'ForwardMatrix2' in w.panel.match_label.text()
                assert d.grab().save(str(out/'export-dialog.png'))
            d.dest.setText(str(dest));d.report.setChecked(True);d.jpeg.setChecked(True)
            d.tiff.setChecked(name=='5DII_DP1M_Color');d.confirm()
            w.start_export(d.stage.currentData(),**d.result_data)
            wait(lambda:not w.busy)
            assert dest.exists() and dest.with_suffix('.jpg').is_file()
            if name=='5DII_DP1M_Color':
                path=dest.with_suffix('.tif')
                with raw_io.tf.TiffFile(path) as t:
                    assert t.pages[0].shape==(3744,5616,3) and 34675 in t.pages[0].tags
                report[name]['icc_tiff']=True
            result=json.loads(dest.with_suffix('.jtf.json').read_text(encoding='utf8'))['result']
            assert result['libraw_equal'] and result['pixel_sha256']==report[name]['source_pixel_sha256']
            report[name].update(dng_matches=True,libraw_equal=True,verified_samples=result['verified_samples'])
            guard=Export(w,w.source,w.config,w.panel.dims.text());guard.dest.setText(str(dest));guard.confirm()
            assert '不会覆盖' in guard.warning.text()
            w.hide_notice()
    w.resize(1480,930);app.processEvents()
    assert all(b.height()>=75 for b in w.demo_buttons)
    shot('welcome')
    QTest.mouseClick(w.demo_buttons[0],Qt.LeftButton)
    wait(ready)
    assert w.config['preset']=='dp1m' and w.config['decode']=='adc'
    check('5DII_DP1M_Color')
    shot('studio-default')
    from unittest.mock import patch
    with tempfile.TemporaryDirectory(dir=out,prefix='qt-single-') as td:
        dest=Path(td)/'一键.dng'
        with patch('studio.new_output',return_value=dest):
            QTest.mouseClick(w.exportbtn,Qt.LeftButton)
            wait(lambda:not w.busy)
        assert list(Path(td).iterdir())==[dest]
        result=w.last_receipt['result']
        assert result['libraw_equal'] and result['pixel_sha256']==report['5DII_DP1M_Color']['source_pixel_sha256']
        report.update(default_single_dng=True,default_pixel_sha256=result['pixel_sha256'])
        w.hide_notice()
    w.panel.colorRequest.emit(False);wait(ready)
    shot('studio')
    check('5DII_Merrill')
    export('5DII_Merrill')
    app.processEvents();app.processEvents()
    w.panel.tabs.button(1).click()
    w.lock.click()
    w.panel.colorRequest.emit(True);wait(ready)
    check('5DII_DP1M_Color')
    w.modes.button(2).click();app.processEvents();shot('color-ui')
    w.modes.button(0).click();shot('merrill-ui')
    export('5DII_DP1M_Color')
    menu=w.panel.entries['filter_mode'].menu
    menu.setCurrentIndex(8);menu.activated.emit(8);wait(ready)
    assert w.config['settings']['filter_mode']==8
    w.modes.button(1).click();shot('filter-ui')
    w.panel.colorRequest.emit(False);wait(ready)
    assert w.canvas.before.cacheKey()==w.canvas.after.cacheKey() or w.canvas.before==w.canvas.after
    w.lock.click();w.panel.tabs.button(0).click()
    v=w.canvas
    middle=QPoint(v.width()//2,v.height()//2)
    QTest.mousePress(v,Qt.LeftButton,pos=middle)
    QTest.mouseMove(v,middle+QPoint(85,0));QTest.mouseRelease(v,Qt.LeftButton,pos=middle+QPoint(85,0))
    assert v.ratio>.54
    QTest.mouseClick(v,Qt.RightButton,pos=middle)
    print('focus',v.pin,v.pixelpos(middle),v.bounds(0),v.before.width(),flush=True)
    assert all(abs(a-b)<1e-4 for a,b in zip(v.pin,v.pixelpos(middle)))
    QTest.mouseClick(w.target,Qt.LeftButton);w.modes.button(2).click()
    assert v.frame=='dual' and v.scale>=3
    shot('detail')
    w.lock.click();ref=v.before.cacheKey()
    w.panel.entries['contrast'].spin.setValue(1.6)
    wait(ready);assert v.after.cacheKey()!=ref and v.before.cacheKey()==ref
    w.undo.click();wait(ready);assert w.config['settings']['contrast']==8/3
    w.redo.click();wait(ready);assert w.config['settings']['contrast']==1.6
    w.reset_btn.click();wait(ready);w.lock.click()
    w.thumbs[3].click();wait(ready)
    assert w.config['stage']=='restore'
    shot('restore')
    w.resize(1040,680);app.processEvents()
    for i in range(6):
        w.panel.tabs.button(i).click();app.processEvents()
        assert w.panel.stack.currentIndex()==i
        assert w.panel.stack.currentWidget().horizontalScrollBar().maximum()==0
    w.panel.tabs.button(4).click();shot('small')
    w.resize(1480,930);w.panel.tabs.button(0).click()
    w.import_json(ROOT/'examples/5DII_GPU_restore.jtf.json');wait(ready)
    check('5DII_GPU_restore')
    w.modes.button(1).click();w.load(samples[1][0],cfg('standard'));wait(ready)
    assert w.meta['decode']=='camf'
    check('DP1M_CAMF')
    w.target.click();shot('sigma')
    export('DP1M_CAMF')
    w.apply_preset('dp1m');wait(ready)
    assert w.config['settings']['spp_tone']==1 and not w.panel.entries['spp_color'].isEnabled()
    shot('sigma-color-ui')
    report.update(controls=len(w.panel.entries),stages=len(w.thumbs),tested=True)
    print('verified',flush=True)
if __name__=='__main__':
    qt=QApplication([]);theme(qt)
    ui=Studio();ui.show()
    report={}
    try:
        exercise(qt,ui,report)
        jtf.local(ROOT/'verification/desktop.json').write_text(json.dumps(report,indent=2,ensure_ascii=False),encoding='utf8')
    finally:
        ui.worker.finish();ui.worker.wait();ui.close()
        if 'frida' in sys.modules:sys.modules['frida'].shutdown()
