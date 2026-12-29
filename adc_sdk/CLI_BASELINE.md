# 早期命令行对照试验

2026-12-20，Windows x64。独立测试代码，仅使用本机已安装的 Adobe 程序。未改动 JSR 或 JDC，未分发 Adobe 二进制文件。没有发布安装包。

## 结论和建议

可以把已安装的 Adobe DNG Converter 作为进程外插件。保留 JSR 现有 RAW 读入、逐张黑白位、融合和输出数值域。让 ADC 从同组的参考原片生成相机 DNG，读取其中的 UniqueCameraModel。给 JSR 的暂存 DNG 写入这个标识后，用 ADC 生成无损封装和完整预览。参考原片处理可以与融合并行。ADC 缺失、超时、没有生成有效文件、回读异常，或者成像相关元数据还未验证时，都应保留原 JSR 输出。

本机安装目录中有主 EXE、adobe_c2pa.dll 和两个 VC 运行库。只读检查本机 EXE 的 200 个 PE 导出名称，包含 80 个 JPEG 相关名称、118 个 zip_ 函数、CreateObject 和 RecordTag。未找到明确的整套 RAW→DNG 导出接口。此检查无法排除私有接口。此原型依赖本机 ADC 及其运行环境，没有实现可独立部署的 Adobe 编解码 DLL。

[Adobe 命令行规范](https://helpx.adobe.com/content/dam/help/en/camera-raw/digital-negative/jcr_content/root/content/flex/items/position/position-par/download_section/download-1/dng_converter_commandline.pdf)提供文件级转换。[DNG SDK](https://helpx.adobe.com/camera-raw/desktop/dng-and-file-formats/digital-negative.html)适合处理 DNG 容器。此次用 -c -p1 生成参考，用 -c -p2 封装成品，统一指定隔离的 -d 目录。输入输出全为文件。

## 真实成品对照

同一组 P2630831，JSR V19.2.1 Classic 2× 的未去伪影成品，12016×8016。见 [result.json](result.json)，内含程序和源文件 SHA-256、转换时间、像素和标签核对。18 项覆盖相机标识、白平衡、矩阵、光源、配置名称、色相饱和度表、外观表及相关配置项。比较字段类型、计数和解码后的值。每一项都与 ADC 直接处理该 RW2 的结果对照。

| 送入 ADC 的文件 | 配置名 | 18 项匹配 | 相对 JSR 的 CFA 差异 |
|---|---|---|---|
| 原始 JSR 成品 | Embedded | 3/18 | 0 |
| 临时副本只修改 UniqueCameraModel | Adobe Standard | 18/18 | 0 |
| 写入 18 项配置并从 JSR 码值重建未压缩中间文件 | Adobe Standard | 18/18 | 0 |

只改机型的副本把 DC-S5M2 改为 Panasonic DC-S5M2。转换前逐项检查了其它 TIFF 标签。转换后 LibRaw 与 TIFF 图块解码均验证 96,320,256 个采样完全相同。CFA、读出黑白位、方向、BaselineExposure 与 JSR 一致。ADC 生成全尺寸 JPEG 预览和新摘要，主预览的位置发生变化。一次实测中原片转换 1.348 秒，成品转换 3.494 秒，不含暂存、回读和比较。没有评测 Lightroom 的实际显色、预览画质或镜头几何。

### 仍需验证

- ADC 直接转原片保留了本样本的 24,080,064 个码值，但 LibRaw 回读的白位与读原片不同。各张按原文件读值处理。
- 参考 DNG 有 565,054 字节 DNGPrivateData 和 184 字节 OpcodeList3。只改机型和重建配置两种结果中都没有这两项。需结合几何、裁切、倍率色差校正状态逐项评估。避免重复校正。
- ADC 生成的 NoiseProfile 与单帧原片相同。尚未证明能描述多帧超分后的实际噪声。
- 试验中，单独写 CFA 主图的一个中间文件得到退出码 0 且无输出。原型检查实际文件，不能仅看退出码。
- 本轮没有测试 Stormer、LinearRaw、非 Bayer、其它 ADC 版本或不同运行环境。不能外推为完整的 Camera Raw 等效。

## 七机型交叉检查

[crops.json](crops.json) 中的 survey 为历史 198 份参考 DNG 的 Model、UniqueCameraModel 去首尾空白后区分大小写比较，152 份不同。差异包括大小写和地区型号，不能据此推断有 152 份会加载失败。

tests 取实拍中心 Bayer 裁片，用 JSR Classic 的真实 DNG 写入器，绕过超分和预览网络，输入预览用等尺寸中灰 JPEG 占位。测试 Sony a7 III、Nikon D850、Canon EOS 5D Mark III、Panasonic G95、OM-1、Fujifilm GFX 50S、Nikon Z8。两种尼康样本原标识已能加载配置，佳能的两个字符串相同，沿用同一组结果。另四种样本从 Embedded 变成 Adobe Standard。七种样本使用参考机型标识后都匹配 18 项。

1152×768 和 512×512 两组的 TIFF 图块核对均无差异。前者 rawpy 读出也全部一致。后者均出现 rawpy 0.27.0 / LibRaw 0.22.1 读取与 TIFF 解码不一致，原因未定位。接入前要按目标读取器和尺寸回归，出现差异保留原输出。

## 早期命令行测试脚本

早期脚本会调用系统安装版，Adobe 会在用户配置目录生成日志。日常复测请使用 README 中的常驻接口。请使用默认断言模式。脚本只保留小型 JSON，输入依赖本机原有素材和 JSR 代码。命令行无窗口调用实现见 [adc_backend.py](adc_backend.py)。

```powershell
$env:TEMP='E:/Temp/bcm18'
$env:TMP=$env:TEMP
$env:PYTHONUTF8='1'
py -3.10 -B check_s5ii.py
py -3.10 -B check_crops.py
```

