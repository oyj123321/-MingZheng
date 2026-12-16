# 模型、数据与复现说明

## 本机颜色分类

本版对人工确认的虚构教学图选区或独立盲评全图做两路颜色分类。默认模式为离线，Flask 不会把图片提交给第三方。普通演示仅需 requirements.txt，颜色分类另需 CPU PyTorch 和下列权重。在启动服务的同一 Python 环境执行：

~~~sh
python -m pip install -r requirements.txt
python -m pip install "torch>=2.6,<3" --index-url https://download.pytorch.org/whl/cpu
python vision.py
python app.py
~~~

若使用 Start.cmd 创建的虚拟环境，改用 .venv\Scripts\python.exe。vision.py 按需从[上游发布页](https://github.com/TonguePicture-SKaRD/TongueDiagnosis/releases/tag/V1.0_Beta)下载两个文件，合计约 229 MB。可改用 MZ_WEIGHTS 指向已有权重目录。未安装权重时文本和人工流程仍可运行。代码仓库不包含这些权重。不要把未知文件替换进 weights。校验值由本次下载计算，并非上游签名。

| 文件 | SHA-256 |
| --- | --- |
| tongue_color.pth | da6d9fc11af12a821e7efd5504a678b602d9818d547bc5d91582c30f32756c22 |
| tongue_coat_color.pth | 73a7f76f185545211ff6ddac645e7d696d356c1d7dfc5ab4eb65053b59e17398 |

[来源仓库](https://github.com/TonguePicture-SKaRD/TongueDiagnosis/tree/0e8ecca688738ce627cdf47a0fc946bceb923859)标注 AGPL-3.0。未核实权重单独授权和训练集来源，公开部署、转发权重或商用前需另做审查。本项目自编适配层参考其 [网络结构与归一化](https://github.com/TonguePicture-SKaRD/TongueDiagnosis/blob/0e8ecca688738ce627cdf47a0fc946bceb923859/application/net/model/resnet.py) 和 [标签编号](https://github.com/TonguePicture-SKaRD/TongueDiagnosis/blob/0e8ecca688738ce627cdf47a0fc946bceb923859/application/routes/model_api.py)。加载只允许权重模式。未执行上游脚本。

与上游完整流水线的区别：不运行 YOLO 或 SAM，使用存档 JPEG 上的矩形裁剪，最长边缩至 448，RGB 通道按上游常量归一化。未验证输入分布偏移带来的误差。短边低于 64、亮度异常、对比度或饱和度不足时仅提示重新核对。阈值是工程筛选，不是舌体检测。非舌图可能输出很高的 softmax 分数。图像分数不能解释为诊断概率，系统不把模型分数转换成寒热方向。

## 可选分割和中文模型

在安装上述颜色模型的 Python 环境中继续执行。下载阶段需要网络。推理阶段只使用本机文件。

~~~sh
python -m pip install -r requirements-models.txt
python models.py
~~~

models.py 从固定版本下载 [TOM_S](https://huggingface.co/orangeshushu/TOM/tree/9d6d43fa5c65a138bd0e2d2aa41b411be0d3a3ee) 和 [Qwen2.5-0.5B-Instruct](https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct/tree/7ae557604adf67be50417f59c2c2f167def9a775)，另需约 1.05 GB 磁盘。文件清单和 SHA-256 见脚本，已有文件同样校验。模型文件不随应用分发，TOM 权重许可和训练数据未独立确认。开发环境为 Windows、Python 3.10、PyTorch 2.12.1 CPU、torchvision 0.27.1。中文模型在 Windows 使用 BF16（仅权重约 1 GB），其他系统使用 float32（仅权重约 2 GB）。数值精度可能影响话题结果。

分割为实验适配。TOM_S 的 backbone 与 timm tiny_vit_5m_224 严格匹配。采用 224 方形输入和 ImageNet 归一化，对 7×7 特征应用权重中的单通道卷积头，将输出双线性放大，取正值最大连通区，外部置黑。未核实原作者的完整预处理和阈值，无法保证复现上游表现。0.5 在掩膜占比低于 3% 或高于 95%、短边不足 64 时拒绝。0.6 的复核规则见下。预览后再次计算并核对图片与掩膜摘要，历史保存范围、摘要和方法。人工框选使用原始图片。

## 0.6 视觉模型

ROI-02 在初次前景占比 0.2% 至 8%（不含上界）时尝试二次定位。取第一次外接框长边的 3.5 倍作为正方形边长，在图像边界内移动或裁剪，再用同一网络分割。二次轮廓面积需在初次的 0.25 至 4 倍内，两次轮廓 Dice 至少 0.35。未通过复核仅可保留符合旧版要求的原始提议。最终面积比例限 0.3% 至 95%，短边至少 32 像素。颜色分析另保留 64 像素要求。两个步骤均可能误判，不能验证输入的解剖部位。

Coat-02 采用五个重叠区域的 RGB、Lab、HSV、色差、亮度细节等 615 个统计特征，分辨率为 96×96。分类器为标准化后拟合的三类逻辑回归，C=0.1。训练导出时将标准化合并到线性系数，验证合并前后分类一致。weights/coat02.json 只保存数字系数、类别和训练摘要，推理无需 scikit-learn。按图片输出相对分数，未做临床概率校准。源数据见 [研究说明](RESEARCH.md)。原版两个颜色权重均应保留以复现对比。

Windows 下首次问诊时若已加载图像计算库则复用当前进程，否则启动独立本机进程，以单线程加载模型原有的 BF16 权重后执行推理，服务退出时释放。0.7 首次启动问诊进程前释放图像权重缓存，下一次分析图像时重新加载。0.9 对已核对摘要的指定 Qwen2 BF16 文件使用 Windows 只读映射，减少页面文件预留。只作本机推理，禁止原地修改或训练这些映射张量。工作进程意外断开时最多重试一次。未改话题或提示示例。

## 0.8 灰黑复核提示

工作台首选分类仍为 Coat-02。另有 coat06.json 与 DINOv2-S 编码器时，在同一选区显示一条灰黑复核提示。该提示不改变原分类，不写入颜色盲评，不向训练图复核者展示。缺失辅助权重时可单独运行原分类。切换问诊时释放缓存的图像编码器。

Coat-05 在原 615 维基础上加入 1310 项明度、饱和度、纹理与暗区分布统计，比较标准化后的三分类与灰黑分离的四分类。Coat-06 对局部色差和冻结 DINOv2-S 特征分别拟合四分类逻辑回归（C=0.001），对两组概率等权平均，将灰与黑相加并乘以 1.55 后重新归一化。固定参数来自验证集探索。训练归一化均只使用训练分区。所有得分仅用于比较。

Coat-06 的灰黑提示阈值是验证集上覆盖至少 85% 原灰黑图片的最高分数阈值（每 0.01 一档），当前为 0.26。提示只是核对线索，判断性能请看首选结果。对照使用公开整图，自动分割或人工选区的分数分布可能不同。只在获准的本机研究环境中准备图片。具体命令见 [复现与复核流程](RESEARCH.md)。

## 0.7 形态和厚薄实验

- Contour-01 取自动掩膜的最大外轮廓。外接框宽高比低于 0.88 或高于 1.12 分别提示较长或较宽。按凸包与两侧轮廓的距离标出凹陷。TOM-S 的低分辨率可能抹平细节，拍摄角度和伸展程度会影响比例。人工框没有可测量的轮廓。
- 灰度图缩放到 300 × 300，排除黑底与边缘后做三个尺度的黑帽变换。中间尺度标出最多 16 个暗线区域。它们可能是阴影或其他纹理。仅自动分割后存在候选且已安装 dsct01.json 时计算轻重分组，界面在人工确认有裂纹后显示。训练与交叉验证见 [研究说明](RESEARCH.md)。
- 可选 thickness.pth 取自上述 V1.0_Beta，使用相同的输入和网络适配方式。SHA-256 为 95c45d2e6b8e99a3eaae224fb1272f2f01fb12765603d8292971db265d0c313b。上游标注 0 Thin、1 Thick，未核实标注对象是舌苔还是舌体。这里只展示原始厚薄输出供对照。苔厚薄由教师独立填写。
- 只取厚薄权重用 python fetch_visual.py --thickness-only。复现迁移实验时用 python fetch_visual.py 下载厚薄及两个冻结编码器 [DINOv2-S](https://huggingface.co/timm/vit_small_patch14_dinov2.lvd142m) 和 [MobileNetV3](https://huggingface.co/timm/mobilenetv3_large_100.ra_in1k)。文件版本和哈希在 coat_transfer.py，仅读取本地 safetensors。使用前请核实各自授权。两个候选仅在离线脚本中使用。

## 问诊与规则

SPAN-01 是可复查的词表和分句规则，保留 Unicode 字符偏移（左闭右开）与原句。否定、时间、非本人和疑问均为局部提示，复杂并列、双重否定、代词和跨句语义可能误判。另可使用下述本机分类器。EDU-02 比较人工方向，教师意见与机器输出独立保存。未通过专家审定。

Qwen 按标点分句，使用固定示例及八类首词元的相对分数，强制选择一个话题。每次最多 24 句、每句最多 180 字。词表语境标签另行计算。多个话题可能被遗漏，无关句也可能被误分。模型无法改写引文或自动给出寒热标签。

## 独立校准实验

盲评库仅用于演练。使用独立且事先裁好的虚构图。固定全图输入，不使用病例框或 TOM 掩膜。两位不同代号对舌色和苔色的完整组合一致才锁定。若存在分歧，第三次标注后没有两份相同的明确组合则排除。无法判断不算共识。入库检查组号、相同图片和工作台示例，不能识别所有变体。0.5 每票验证本机账号密码，仍不核验教师资质，盲评界面隐藏他人选择和模型分数，不提供账户隔离。请由组织者独立管理分组和参与者，禁止重复使用留出集调参。分歧排除或模型失败均可能引入选择偏差。累计结果随新增样本变化。

CSV 仅包含完成分类的组号、分组、共识标签与分数。页面在校准组少于 9 或没有留出组时不展示覆盖率。9 仅为 90% 目标下不必默认保留全集的计算门槛，不能用于判定样本量充分。没有真实独立研究结果。

calibrate.py 使用 1 − p(真实类别) 和向上取整的 (n+1)×target 秩。超出校准样本量时保留所有类别。每类任务单独输入 CSV，首行为以下两种之一：

~~~text
group_id,split,gold,淡白,淡红,红,绛,青紫
group_id,split,gold,白,黄,灰黑
~~~

每个独立样本组只允许一行，split 为 cal 或 test，gold 为人工参考颜色标签，分数按列填写 0 到 1 的原始小数分数（如 0.35）。不得混用同一对象或同一张图的变体。脚本只检查显式组号，不能识别隐藏重复。输出目标值、实际留出覆盖率、平均集合大小、空集及全集数量。页面可对盲评库中已锁定的样本运行同一算法，不能据此宣称证型覆盖率。需要独立标注、可交换样本和固定模型；示例不能充当实测。

~~~sh
python calibrate.py tongue_color color.csv --target 0.9
python calibrate.py tongue_coat_color coat.csv --target 0.9
~~~

单元测试包括数值构造、重复组、缺少留出集、图像质量、引文语境。完整流程测试使用临时库和合成色块，在 PowerShell 设置 $env:MZ_INFER='yes' 后运行 python smoke.py。虚构流程测试与 0.5 公开研究资料评测分别运行，见 RESEARCH.md。


完整浏览器回归同时设置 MZ_INFER=yes 和 MZ_FULL=yes，再运行 python smoke.py。覆盖分割预览、重新画框、分句回溯、双人标注与 CSV 下载。
