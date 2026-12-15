# 模型、数据与复现说明

## 本机颜色分类

本版只对人工确认的虚构教学图框选区域做两路颜色分类。默认模式为离线，Flask 不会把图片提交给第三方。普通演示仅需 requirements.txt，颜色分类另需 CPU PyTorch 和下列权重。在启动服务的同一 Python 环境执行：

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

## 问诊与规则

SPAN-01 是可复查的词表和分句规则，保留 Unicode 字符偏移（左闭右开）与原句。否定、时间、非本人和疑问均为局部提示，复杂并列、双重否定、代词和跨句语义可能误判。未接入语言模型。EDU-02 比较人工方向，教师意见与机器输出独立保存。未通过专家审定。

## 独立校准实验

calibrate.py 使用 1 − p(真实类别) 和向上取整的 (n+1)×target 秩。超出校准样本量时保留所有类别。每类任务单独输入 CSV，首行为以下两种之一：

~~~text
group_id,split,gold,淡白,淡红,红,绛,青紫
group_id,split,gold,白,黄,灰黑
~~~

每个独立样本组只允许一行，split 为 cal 或 test，gold 为人工参考颜色标签，分数按列填写 0 到 1 的原始小数分数（如 0.35）。不得混用同一对象或同一张图的变体。脚本只检查显式组号，不能识别隐藏重复。输出目标值、实际留出覆盖率、平均集合大小、空集及全集数量。未接入在线推理，不能据此宣称证型覆盖率。需要独立标注、可交换样本和固定模型；示例不能充当实测。

~~~sh
python calibrate.py tongue_color color.csv --target 0.9
python calibrate.py tongue_coat_color coat.csv --target 0.9
~~~

单元测试包括数值构造、重复组、缺少留出集、图像质量、引文语境。完整流程测试使用临时库和合成色块，在 PowerShell 设置 $env:MZ_INFER='yes' 后运行 python smoke.py。未采集或验证真实患者资料。
