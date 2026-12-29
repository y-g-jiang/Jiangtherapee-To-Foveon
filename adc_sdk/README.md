# JSR 桌面版 · ADC 18.7 常驻转换原型

Windows x64，2026-12-20。本地独立试验，JSR V19.2.1 和 JDC 工程、正式包、原片均未改动。

## 接入边界

[resident.py](resident.py) 从本目录的 local_runtime 启动一次原版 ADC，在初始化完成后保持同一转换上下文。[resident.js](resident.js) 通过 Frida 在该子进程的原线程上调用 ADC 内部的单参数分发函数，转换、预览大小和压缩选择均走该函数。启动参数只含选项和空的临时输出目录，文件名在 ready 后才逐张传入。一个会话串行处理，不开启网络端口。退出后临时影像失效。

原型只支持 [runtime_files.py](runtime_files.py) 所列的四个未修改文件，约 269.4 MB。当前目录已准备好本机私有测试副本，运行入口不会从系统安装目录查找或下载 ADC。版本不符直接停止。仍需保留原版程序，未抽出独立的编解码 DLL。数组与 ADC 之间通过临时 DNG 交换，当前没有直接传递像素指针。内部接口可随版本变化。

[资源记录和实测](resident_result.json)显示，受测进程使用项目目录里的 adobe_c2pa.dll。该进程的 Adobe 用户目录、常用公共数据目录由工作进程单独映射到 E 盘临时目录，系统设置不变。仅检查了匹配路径的成功文件打开操作，无法覆盖所有依赖。开发机本身装过 Adobe 软件，未在无 Adobe 环境的干净系统验收。早期命令行对照试验曾更新 C 盘 CameraRaw 的两份应用日志，后续常驻测试没有再更新它们。

私有测试文件不在版本控制范围，未向外分发。公开提供软件前需核实适用的 [Adobe 条款](https://www.adobe.com/legal/terms.html)、具体产品许可及再分发授权。这里未确认可将 Adobe 二进制随 JSR 发布。

## Python 接口

本机使用 Python 3.10 x64、Frida 17.24.3、NumPy、tifffile、imagecodecs 和 rawpy 0.27.0。Frida 也可使用本机已有的 E:/Tools/frida-17.24.3。复用 [jsr_plugin.py](jsr_plugin.py) 中的 Converter。建议桌面端用下方标准输入输出接口，让调试运行库的临时文件也随宿主退出回收。

```python
from jsr_plugin import Converter, inspect, read_tags, read_bayer, read_jpeg, save_new

with Converter() as adc:
    ref = adc.reference(original_raw)
    identity = inspect(ref)["identity"]
    profile = read_tags(ref)
    sensor = read_bayer(ref)
    result = adc.finish(jsr_classic_dng, ref, preview="full")
    jpeg = read_jpeg(result)
    save_new(result, new_output_path)
```

- `reference(raw)` 生成参考 DNG。对同一份参考调用 inspect、read_tags、read_bayer 都不再触发转换。read_tags 可指定 DNG 标签编号。
- `convert(source, preview="standard", compressed=True)` 生成临时 DNG。preview 还可选 none 和 full。只需要线性转换时另开 Converter(linear=True)，该模式未做同等回归。
- `decode(raw)` 调用 ADC 生成无压缩 DNG，再返回存储的 Bayer 数组和关键标签。样本处于 ADC 数值域。JSR 仍从每张原片独立读取 LibRaw 黑白位及 CFA 信息。
- `encode(array, ref, cfa=..., black=..., white=..., baseline=..., orientation=...)` 接受 JSR 最终量化的二维 uint16 Bayer 数组。参数按本次输出提供，当前只支持标量黑白位，长宽为偶数且各不小于 128。调用者要提供对应原片，确保色彩空间与参考一致。
- `finish(jsr_classic_dng, ref)` 处理已有 Classic 成品。检查厂商和型号，临时副本只修改 UniqueCameraModel。仍需调用者确保原片属于对应的那一组。encode 和 finish 都核对 CFA、黑白位、方向、基准曝光以及 TIFF 与 LibRaw 两路像素，失败不提交。save_new 仅新建 E/F 盘文件。
- `read_jpeg(result)` 取最大单条带 JPEG。没有独立 JPEG 时会报错。会话内不再需要的临时 DNG 可主动释放。ADC 失联或超时后关闭会话，保留 JSR 原输出。

## Rust 或其他桌面宿主

在插件目录无窗口启动一次 `py -3.10 -B bridge.py`，使用 UTF-8 标准输入输出，一行一个 JSON 对象，等待 ready 后再发送。不要将这个本地接口暴露到网络。以下路径仅示意。每次以实际返回的 handle 为准。

```json
{"id":1,"op":"reference","source":"E:/photos/shot.RW2"}
{"id":2,"op":"finish","source":"E:/photos/JSR.dng","reference":1,"preview":"full"}
{"id":3,"op":"preview","handle":2}
{"id":4,"op":"save","handle":2,"destination":"E:/photos/new.dng"}
{"id":5,"op":"release","handle":2}
{"id":6,"op":"close"}
```

还支持 convert、decode 和 encode。decode 返回临时 .npy 路径和标签。encode 的 source 是 uint16 .npy，另传 reference、cfa、black、white、baseline、orientation、preview。最多保留 8 个未释放结果，退出时全部回收。调用方只在 ok 为 true 时消费结果。见 [协议测试](test_bridge.py) 和 [测试记录](bridge_result.json)。

## 已验证范围

- [常驻回归](verify_resident.py) 同一 PID、同一线程接收 12 次任务，含故意损坏的一份输入。随后正常任务成功。七种机型的全尺寸原片和历史 ADC 18.7 参考输出共 231,050,336 个 CFA 采样逐值一致。按 META 清单核对矩阵、白平衡、私有块、裁切、Opcode、噪声等字段，无差异。只比较两边实际存在的字段及缺失情况。
- S5II 实拍 Classic 2× 成品经过 finish 和 encode 两条路径，96,320,256 个采样分别通过两种读法，匹配 18 项机型和色彩相关字段，生成 12016×8016 JPEG 预览。两条路径的 JPEG 不同，未验证主观显色或 Lightroom 最终效果。
- 参考 RAW 直接转换有 DNGPrivateData 和 OpcodeList3。两条超分输出都没有自动恢复这些信息。单帧噪声模型也未验证适用于多帧合成。涉及几何、镜头校正、噪声和原始元数据的场景先保留原结果。未集成到正式桌面应用。
- [前期 CLI 对照](CLI_BASELINE.md) 记录了仅改机型与整套色彩字段迁移的比较，以及 512×512 小裁片在当前 LibRaw 下的回读异常。该尺寸应保持失败回退。

本机复测可运行 `py -3.10 -B test_bridge.py`。完整回归使用 `py -3.10 -B run_verification.py`，依赖原有样本库，耗时与硬件有关。
