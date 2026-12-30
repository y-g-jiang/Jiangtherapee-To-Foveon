# Jiangtherapee-To-Foveon

[![Star this repo](https://img.shields.io/badge/%E2%AD%90%20Star-this%20repo-ffd24a?style=flat-square)](https://github.com/y-g-jiang/Jiangtherapee-To-Foveon) [![Donate](https://img.shields.io/badge/%E2%9D%A4%20Donate-Support_Me_QR_Code-ff6b6b?style=flat-square)](https://github.com/y-g-jiang/Support_Me_QR_Code)

Windows x64 · 桌面界面和控制台 1.3

> **仓库说明（2026-12-30）**：本仓库含源码、预设、验证记录，以及 ADC SDK 适配器 `adc_sdk/` 和 DNG 目录工具 `adc_shell/shell.py`。预编译 EXE 与 `qt_runtime/`（PySide6 桌面组件）见 GitHub Releases，大型 `examples/` 样片未入库。`adc_sdk/local_runtime/` 的 Adobe DNG Converter 18.7 运行时文件未随仓库分发，需自备后放入该目录（清单与 SHA-256 见 `adc_sdk/runtime_files.py`）。

## Star 与捐助

如果这个项目对你有帮助，欢迎到 [GitHub 给本项目点 Star](https://github.com/y-g-jiang/Jiangtherapee-To-Foveon)，或 [捐助支持后续开发](https://github.com/y-g-jiang/Support_Me_QR_Code)。


## 拖入原片，直接导出 DNG

[打开桌面版](Jiangtherapee-To-Foveon-GUI.exe)　[默认界面](verification/studio-default.png)　[三通道样片](examples/5DII_DP1M_Color.dng)

1. 拖入一张 RAW。默认使用 GRL-S 神经网络解拜尔，预设为「适马 DP1 Merrill」。颜色匹配和实测影调均为 100%，创意滤镜关闭。
2. 保持第 7 步「最终输出」，点击「导出 DNG」或按 Ctrl+S。默认只生成一份 16 位三通道 Linear DNG，附带内嵌预览，保留原生像素间距。直接把文件拖到控制台 EXE 图标也可以使用这套默认值。
3. 需要指定路径或添加 TIFF、预览 JPEG、参数报告时，点导出按钮旁的箭头或按 Ctrl+Shift+S。若查看前六步并导出，文件只包含所选节点前已完成的处理。

普通相机采用自身标定变换到工作 RGB 后再套用 DP1 Merrill 的颜色和影调。5D II 使用实拍配对标定，其他彩色机型采用通用近似。原生 DP1 Merrill 的 X3F 由 CAMF 读取三层时只叠加实测影调，避免对原生适马再套一次跨机身映射。

[15 个输入的整图导出记录](verification/adc-coverage.json)　[矩阵与多通道测试](verification/adc-matrices.json)　[控制台拖入测试](verification/cli-default.json)　[界面导出测试](verification/desktop.json)

## 适马色彩与滤镜

**[启动桌面版](Jiangtherapee-To-Foveon-GUI.exe)**　[色彩界面](verification/color-ui.png)　[色轮实测](verification/color-match.png)　[黑白红镜示例](verification/filter-ui.png)　[5D II 16 位 TIFF](examples/5DII_DP1M_Color.tif)　[5D II 线性 DNG](examples/5DII_DP1M_Color.dng)

点击「色彩 → 恢复原色」可关闭新增的色彩处理。再次点击「套用 DP1 Merrill」会保留已调整的降噪与锐化，自动切到第 7 步。也可以直接选择「适马 DP1 Merrill」预设重新开始。上方图钉能固定当前图作为参考。

| 控制 | 使用方法 |
|---|---|
| 适马色彩匹配 | 强度从 0 到 1。只看色彩变化时将影调降至 0。颜色匹配时按输入亮度归一化。原生 DP1 Merrill 直接使用三层解码，跳过跨相机映射。 |
| SPP 实测影调 | 按 4096 点实测通道曲线调整影调。调到 1 时，按这组 5D II 与 DP1 Merrill 的标定补偿两张原片的曝光差。不同光线可另调基础曝光。 |
| 创意滤镜 | 鲜明、柔和人像、暖调、冷调、黑白中性，以及黑白黄、橙、红、绿、蓝镜。彩色玻璃滤镜的黑白效果由通道权重模拟。这十种滤镜属于独立实现，没有逐一对照厂商模式。 |
| 滤镜强度、冷暖和绿／洋红 | 可单独调节。滤镜强度归零只去掉所选滤镜，保留前面的颜色匹配和影调。 |

开启这些控制后，DNG 主图以线性光数值保存处理结果。开启影调会改变场景原有的亮度关系。外部 RAW 软件与 ADC 预览还可能添加各自的色调曲线。需要与界面显色一致时，在另存为中勾选 16 位 sRGB TIFF。原片仍是重新调整全部处理的依据。

```powershell
Set-Location 'E:/Workspaces/Jiangtherapee-To-Foveon'
$raw = 'E:/UserData/bcm18/Downloads/50c3f112462f47279cad103802b815d6.cr2'
.\Jiangtherapee-To-Foveon.exe $raw -o '.\edits\适马色彩.dng'
.\Jiangtherapee-To-Foveon.exe $raw --spp-color 1 --spp-tone 0 --tiff -o '.\edits\仅改颜色.dng'
.\Jiangtherapee-To-Foveon.exe $raw --preset dp1m --filter-mode 8 --filter-mix 1 --tiff -o '.\edits\黑白红镜.dng'
```

### 测量边界

使用 DP1 Merrill 同张标靶的 SPP 6.10 锐度 0 官方 TIFF 和 5D II 的 ADC 标准显影，对应取样 24 个色块。按实测曲线反求参考输入，用归一化红绿差、蓝绿差和三次多项式拟合颜色响应，再通过 wgpu 施加色彩、影调和滤镜。未改变基础降噪和锐化的计算。启用后只作用于第 7 步。使用其他机型时按通用线性 RGB 近似，跳过这组 5D II 的平均曝光补偿。GRL-S 与 wgpu 解码与 ADC 解码也可能有差异。

- 按开启前的 5D II 亮度逐块对齐，18 个参与校准的彩色块相对官方 TIFF 的平均 ΔE00 从 2.65 降到 0.78。另取同一画面色轮三圈各 12 点，不参与拟合，平均 ΔE00 从 2.56 降到 1.09。
- 保留实拍亮度计算的内部逐块留出检验中，每次用其他 23 块预测余下一块。18 个彩色块平均 ΔE00 为 1.39。该结果包含亮度差，使用同一组照片，无法代表其他场景。
- [拟合记录](verification/profile-fit.json)　[实际 DNG 色差、滤镜和旁路验证](verification/color-validation.json)　[校准脚本](fit_merrill.py)　[检验脚本](verify_color.py)　[GPU 色彩处理](color.wgsl)。程序只需同目录 dp1m_color.npz、color_profile.py 和着色器。使用时无需加载官方 TIFF 或 SPP 软件。

## 桌面显影

**[Jiangtherapee-To-Foveon-GUI.exe](Jiangtherapee-To-Foveon-GUI.exe)**　[全图](verification/studio.png)　[佳能并排对照](verification/detail.png)　[适马滑动对照](verification/sigma.png)　[色卡实测](verification/color-comparison.png)

- 直接双击带橙色三层图标的 GUI。拖入单张原片，也可以点击首页的 5D II 或 DP1 Merrill。打开原片旁的小箭头可切换样片与本次打开的文件。左上角选择原片，右侧选择解码和预设。ADC 未能线性解码的 DP1 Merrill X3F 自动尝试 CAMF。
- 画布有单图、滑动对比、同步并排三种视图。默认左侧显示未调节的解码结果，右侧显示所选处理阶段。点击图钉固定当前结果做对照，再次点击恢复原片。按住空格临时查看对照。半黑半白按钮切换白色与深灰背景。
- 滚轮绕指针缩放，拖动平移，双击在 100% 与全图间切换。右键选定底部七张图的取样位置，点「跟随视图」取消固定。两张实拍样片可点「版画」定位。100% 按屏幕物理像素显示。底栏坐标相对转正后的默认裁切，RGB 对应鼠标所在侧的显示值。
- 点底部缩略图或按 1 至 7 切换节点。右侧 6 个选项卡涵盖 38 项处理参数，控件支持键入数值。双击滑杆或名称恢复本项。预设右侧的省略号可导入或保存 JSON，也可拖入控制台的 .jtf.json。Ctrl+Z 和 Ctrl+Y 撤销与重做。切换解码会重新读入原片，重置历史。
- Ctrl+S 一键导出当前节点，Ctrl+Shift+S 打开另存为。E/F 原片默认同目录创建「原文件名.JTF.dng」，重名时自动增加编号。其他盘的原片由桌面版保存到项目 edits 目录。导出通过校验后可打开文件夹。
- 通过命令行传单张原片路径也可直接进入界面。继续使用本机 ADC、Python 和 GRL-S。保留项目目录的 qt_runtime（PySide6 Essentials 6.8.3 桌面组件）、WGSL、Python 代码、标定数据和 EXE。本地编译用 build.ps1，GUI 的 --self-check 不显示前台窗口。
- 预览和输出共用原生像素处理路径。GPU 在 DNG 量化后额外执行 desktop.wgsl，将相机数据转换为屏幕 sRGB，直方图从该显示图抽样。此显示转换不会写到 DNG。首次加载包含解码。当前图的处理缓存驻留内存，切换文件时释放。关闭时会等待正在执行的 ADC 调用安全返回。

### 关掉色彩匹配时的核验记录

[桌面版实测](verification/desktop.json) 由 verify_studio.py 生成。5D II 的 ADC 解码和 DP1 Merrill 原片分别经 GUI 导出，16 位通道值与控制台示例逐个一致。5D II 的 ADC、wgpu 和 DP1 Merrill 的 CAMF 预览与全图回读后相同显示转换的最大差均不超过 1 个 8 位码值。GRL-S 用控制台验证过整图，未在 GUI 下重复计时。

[颜色测量](verification/color-transfer.json) 使用 5D II 的 ADC 标准预设，适马参考为官方 SPP 6.10 的 SPP610_Zero.tif。18 个色块各取中心 64×64（佳能）或 56×56（适马），显示范围限幅后在线性 RGB 求均值，逐色块对齐亮度，再计算 D65 参考白的 CIEDE2000。5D II 处理前后平均差 0.0042，与适马的平均差分别是 2.648 和 2.650。版画区域逐像素对齐亮度，差值中位数 1.94。直接检查限幅前的线性数据，青色块有负红分量，在末级锐化中被截为零。这个特例在显示限幅后不明显。不同相机的拍摄条件、色调曲线也会影响色差。这张照片不能代表全部光源和场景。脚本为 check_color.py 与 color_report.py。

## 命令行入口

双击 [Jiangtherapee-To-Foveon.exe](Jiangtherapee-To-Foveon.exe)，将一张原片拖进窗口，按回车选择预设和解码。选择 2 只做至补回明暗，选择 5 进入交互调参。若想直接用 DP1 Merrill 默认参数，把原片拖到 EXE 图标上即可。控制台不启动 SPP。

[5D II 七步](verification/5DII-steps-01.png) · [DP1 Merrill 七步](verification/DP1M-steps-01.png) · [佳能处理前后](verification/印刷人像-view-01.png) · [原生适马与官方 SPP](verification/portrait.png) · [示例 RAW](examples) · [预设](presets)

## 输出与使用

输出 16 位三通道 Linear DNG，每像素保留三个线性样本。处理始终以原生坐标为准。RAW 主图保留线性数据，ADC 负责最终无损 JPEG 编码和预览生成。可继续在 RAW 编辑器中调白平衡与曝光。已执行的解拜尔、降噪、反差、锐化和高光裁切不可逆，应保留原片。

控制台默认同目录仅另存 原文件名.JTF.dng。加入 --report 可另存 .jtf.json 记录全部参数、像素摘要、机型、裁切、解码与耗时。--jpeg、--tiff 分别另存预览和显色成品。控制台已有同名目标时会报错。新文件只写 E 或 F 盘。其他盘的原片用 -o 指到 E 或 F。程序不递归扫描目录，不上传原片。

以下命令在 PowerShell 运行。路径含空格时保留引号。

```powershell
Set-Location 'E:/Workspaces/Jiangtherapee-To-Foveon'
$raw = 'E:/UserData/bcm18/Downloads/50c3f112462f47279cad103802b815d6.cr2'
.\Jiangtherapee-To-Foveon.exe $raw --tune --jpeg -o 'E:/Workspaces/Jiangtherapee-To-Foveon/edits/5D2.dng'
```

控制台出现 JTF> 后逐行输入下列命令。view 生成左右对照 PNG，展示时用最近邻放大。左边为解码，右边为当前处理结果。这份快速预览采用线性矩阵和 sRGB 显示曲线。DNG 内嵌 JPEG 是另一条独立的 ADC 显影路径。

```text
steps 1308 1414 143 137 4
view 1308 1414 143 137 5
stage restore
view 1308 1414 143 137 5
stage final
contrast=1.8 sharpness=0 denoise=1.2 chroma=0.95
view 1308 1414 143 137 5
save
preset standard
sharpness=-2
save
quit
```

steps 一次生成七个节点和第一格到第七格的显示绝对差放大四倍图。第 4 格固定 k = 1，第 5 格在同一平滑底色上使用当前 k 重新计算，二者不叠乘。第 6 格相对第 5 格才是末级锐化的贡献。第 7 格加上高光和色彩调节。steps 不改变 save 选定的输出节点。输入 help 可以查看 38 个参数的当前值和范围。

view 和 steps 的参数依次是起点 X、起点 Y、宽、高、整数放大倍数。坐标从默认裁切左上角的 0 开始，按存储方向。DP1 Merrill 版画可用 `view 1074 1178 120 116 6`。只裁取所需带边界区域做 GPU 计算，不更改整张 RAW。调参期间原片只解码一次。save 另存整图，自动编号。save 后面也可以直接写新 DNG 路径。show 显示所有参数，export 后跟 JSON 路径导出设置，reset 回到进入调参时的设置。

### 一次导出和批量处理

```powershell
.\Jiangtherapee-To-Foveon.exe $raw --preset standard --jpeg -o '.\edits\标准.dng'
.\Jiangtherapee-To-Foveon.exe $raw --decode wgpu --contrast 1 --sharpness 0 -o '.\edits\补回加锐度零.dng'
.\Jiangtherapee-To-Foveon.exe $raw --decode grl-s --stage restore -o '.\edits\GRL仅补回.dng'
.\Jiangtherapee-To-Foveon.exe $raw --config '.\examples\5DII_GRLS.jtf.json' --contrast 1.5 -o '.\edits\GRL反差1.5.dng'
.\Jiangtherapee-To-Foveon.exe $raw 'E:/UserData/bcm18/Downloads/d17cf36b684c4d3687212d096d133089.x3f' -o '.\edits\批量'
.\Jiangtherapee-To-Foveon.exe --preset quiet --write-config '.\edits\柔和.json'
.\Jiangtherapee-To-Foveon.exe --devices
.\Jiangtherapee-To-Foveon.exe --check
.\Jiangtherapee-To-Foveon.exe --help
```

--config 可以读取完整回执、预设 JSON 或只含处理参数的 JSON。显式 --preset 从指定预设重新开始，取代配置中的图像参数。单个命令行参数优先。GPU 设备、分带行数、预览与压缩选项每次独立指定。

## 调整顺序

| 参数 | 作用 |
|---|---|
| --stage decoded / despeckle / smooth | 看解码、去斑、平滑底色 |
| --stage restore | k 固定为 1，只补回明暗，停在末级锐化前 |
| --stage contrast | 使用 --contrast 的 k，停在末级锐化前 |
| --stage sharp / final | 加入锐化，或继续高光去色、饱和度与增益 |
| --preset dp1m | 默认启用 DP1 Merrill 颜色和实测影调，k = 8/3，末级锐度 0 |
| --preset standard / restore | 标准 k = 8/3，补回 k = 1。两者默认都走锐度 0 的末级处理 |
| --preset clean / quiet / detail / neutral | 低反差降噪、柔和、细节、直通解码 |
| --sharpness | −2 停用末级，0 为增益 1，+2 为增益 3，中间档分段插值 |
| --denoise / --radius / --chroma | 三层联合降噪尺度、搜索半径、平滑底色混合比例 |
| --grid | 只调平滑分支。0.875 使用 7/8 网格，1 在原像素网格上算 |
| --luma-filter / --ratio-mix / --edge | 调节明暗滤波、明暗比混合、方向选择宽容度 |
| --threshold / --relative-limit / --absolute-limit | 控制末级细节阈值、相对上限与绝对上限 |
| --highlight / --highlight-start / --highlight-width | 高光去色量、开始标尺、过渡宽度 |
| --layer-matrix / --layer-scale | 拜尔相机的虚拟三层矩阵与白点标尺，矩阵按行输入 9 个逗号分隔的数字 |
| --noise-a / --noise-b / --noise-c | 各输入三个系数，定义每一层的噪声方差多项式 |
| --blend | 0 为旁路，1 为完整效果。仍保留 --exposure 设置 |
| --gpu / --rows | 选择设备或降低每批行数。默认 640，显存紧张可用 128 |
| --preview / --jpeg / --uncompressed | 嵌入 standard、full 或 none 预览，另存 JPEG，改为无压缩 |
| --no-camf-profile | 关闭与本机适马样片匹配的额外平场和末级通道增益 |

其他参数、允许范围和默认值见 --help。三元参数示例为 `--rgb-gain 1.01,1,0.98`。参数名在 JSON 中使用下划线。若目的是只看补回明暗，选择 --stage restore。若想保留锐度 0 的末级，选择 --preset restore。

## 实现

1. 调用本机 JSR 的 ADC 18.7 SDK。默认 --decode grl-s 使用同一份 ADC 传感器输入，原始 GRL-S 权重、PyTorch CUDA、每块 512 像素核心加 64 像素边界。--decode adc 直接解出线性相机 RGB。--decode wgpu 让 ADC 解包拜尔原始马赛克，由 WGSL 计算 5×5 插值、拉普拉斯校正与方向选择。两种自选解码限定标准 2×2 拜尔。部分额外黑位、线性化和光学指令需要用 ADC 解码。所有模式都不以 JPEG 为起点。
2. 每张使用 ADC 在当前数值域报告的黑白电平、有效区、默认裁切、CFA 和拍摄白平衡。从 ADC 输出的主目录和 RAW 目录读取颜色信息。优先选择有效的 ForwardMatrix，缺失或无效时使用 ColorMatrix，均按 2、1、3 的顺序尝试。ColorMatrix 路径合并通道平衡、相机校准和拍摄白点，再用 Bradford 色适应转到 D65。变换到线性 RGB 后用此前 DP1 Merrill 的 CAMF 逆矩阵构造估算三层。输出回到原相机响应坐标，保留 ADC 提供的相机标定、白平衡、方向、拍摄信息和适用的镜头指令。默认矩阵没有双光源插值。多于三通道的彩色输入通过满秩矩阵降到三个工作通道，用对应的线性 RGB 标定写回。线性输入若带查找表或逐行列黑位，按分带处理。无法得到有效三色变换、仍留有必须先执行的校正指令或回读失败时会停止导出。
3. DP1 Merrill 的 TRUE + CAMF 第四版 X3F 经本地独立解码读取实际三层，做遮光区估黑、坏点和随光圈和对焦距离变化的平场校正。与之前 ISO 100、F5.6、记录物距和自定义白平衡匹配的样片还使用独立均匀平场测得的 147×98 残差表与通道增益。原生层输入不需要估算三层。输出为线性 sRGB 基色的 DNG，ADC 负责封装。当前只验证了 DP1 Merrill 这张实拍。其他 X3F 格式不保证支持。
4. 六个 wgpu FP32 计算阶段依次完成解包与三层映射、去斑、平滑网格采样、三层联合滤波、方向明暗与反差、限幅锐化和输出打包。每带只上传一次，回读一次。网格相位用整数对齐。三层共用权重，方差为 a + b |p| + c p²，亮侧增益为 1 + k(r − 1)，暗侧为 1 / [1 + k(1/r − 1)]。明暗比稳定常数为 5，滤波分量占约 19.46%。末级以三通道和的 3×3 残差求细节，按原比例回加，默认同时限于 35% 及 1000 个工作码值。
5. 将处理后线性三通道交给 ADC 重新生成 DNG。对照解码后的传感器阵列核验裁切、白平衡和颜色矩阵等，tifffile 与 LibRaw 分别逐通道读回。核验失败不发布该 DNG。预览和原片显影软件的色调映射会改变观看效果。

相机上的不同光谱响应和物理噪声不会因软件处理而变成 X3。自适应半径、去斑检测、方向明暗滤波、缩放及边缘处理为独立近似。程序不调用适马专有 DLL。默认适马色彩预设把颜色和影调写入三通道主图。「保留原色」预设关闭该处理。

## 本机实拍

| 原片和解码 | 参数 | 解码或解包 | wgpu 整图处理 | DNG |
|---|---|---:|---:|---|
| 5D II，ADC 线性 | 标准 | 2.18 秒 | 0.416 秒 | [打开](examples/5DII_Merrill.dng) |
| 5D II，ADC 马赛克再用 wgpu 解拜尔 | 补回，锐度 0 | 1.56 秒 | 0.305 秒 | [打开](examples/5DII_GPU_restore.dng) |
| 5D II，GRL-S | 标准 | 97.49 秒 | 0.381 秒 | [打开](examples/5DII_GRLS.dng) |
| DP1 Merrill，CAMF 实际三层 | 标准 | 1.31 秒 | 0.367 秒 | [打开](examples/DP1M_CAMF.dng) |

以上是 RTX 3090 Ti 上的单次记录。wgpu 一列包括上传、分带计算和回读。第二行的解拜尔在这一列中。第一、二行用的反差不同，不能把两张的差异全归到解拜尔。启动、SDK 初始化、压缩、写盘和核验另计。分别从命令行启动并生成 JPEG、压缩 DNG 和配置的第一、二行全程用时为 8.79 秒和 7.48 秒。

官方 SPP 6.10 对比取同张 DP1 Merrill 版画上的 120 × 116 像素。使用同一条实测显示曲线后，按 0 至 255 计算，两边的通道绝对差均值 2.70，95 分位 8.18，最大值 83.43。有少数局部差异较大。结果只代表这块裁切和这组拍摄条件。上述旧版「保留原色」对照中，该显示曲线只用于核验。steps 一律用 sRGB 曲线，因此与官方对照图的亮度会有区别。

## 文件与验证

- [GPU 自检和实测中间量复验](verification/gpu.json) 与 [端到端原片局部误差](verification/reference.json)。前者使用已记录输入，后者使用原片重新解码，二者口径不同。
- [三通道 DNG 的再次回读](verification/roundtrip.json)。直通模式验证了第二次输入 DNG 后所有相机通道不变。
- [参数文件](presets) 与 [示例回执](examples)。同一份回执可作为下一次的 --config 输入。

- [两条路径的参数回放与依赖版本](verification/replay.json)。分别重跑 ADC、wgpu 时，同一路径生成的两份 DNG 的像素摘要相等，封装文件的字节有差异。
- [重新读回成品和分步预览的核验](verification/examples.json)。四张样图经过 tifffile 与 LibRaw 回读。用同一显示转换后，两个原片的第 7 格均与整图对应范围相同。脚本为 [verify_examples.py](verify_examples.py)。

重新编译本地入口可运行 [build.ps1](build.ps1)。在项目目录下用本机的 Python 3.10 运行 verify_examples.py 即可重验成品。如要回放中间数据，tests.py 和 verify_reference.py 接受同一个参数 `E:/Workspaces/Sony-PixelShift-20261229/spp/binary/proof`。只跑合成自检可直接用控制台的 --check。

本程序按本机安装环境运行。EXE 为控制台入口，同目录的 Python、WGSL 和标定文件须保留。解释器默认取本机 Python 3.10，可通过 JTF_PYTHON 覆盖。ADC 适配器在 adc_sdk/，DNG 目录工具在 adc_shell/shell.py；可用环境变量 JTF_ADC_SDK、JTF_ADC_SHELL 覆盖。adc_sdk 需要的 Adobe DNG Converter 18.7 运行时（local_runtime/）未随仓库分发，请自备并放到 adc_sdk/local_runtime/。默认解码 GRL-S 额外读取 E:/Workspaces/S5-four-1227，可用 JTF_GRL 改路径；没有 GRL-S 权重或 CUDA 时请用 --decode adc 或 --decode wgpu。仓库不分发 GRL 模型或 SPP。

