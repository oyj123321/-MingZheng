# 外部舌图接入与独立验证

**2.1.3 更新**　TongueDx2 已有五折与测试表，按 [研究资产说明](DX213.md) 使用多表核验和历史基线接入。下方单表接入说明与申请草稿保留给其他批次，不用于判定此批次是否可用。

## 获取和授权

- [TMC-Tongue · Dryad](https://datadryad.org/dataset/doi%3A10.5061/dryad.1c59zw48r) 由 Gao Longfei 发布。Dryad 要求登录。该版本 shezhen_datasets1.zip 为 2,343,406,842 字节，SHA-256 见 dataset_check.py，来源为 Dryad 公开文件元数据。[作者另列的百度网盘入口](https://github.com/m28805746-max/Intelligent-tongue-diagnosis-detection-dataset) 可能对应不同版本，摘要不符时请单独核对，不混用标签。
- [TongueDx 作者说明](https://github.com/tonguedx/tonguedx) 和 [申请表](https://forms.gle/GJfuYKZwjYTRUdJH6)。本人填写邮箱、全名、院系机构和国家或地区、详细研究用途，阅读并确认适用条款。作者标注 CC BY-NC-SA 4.0，仅限非商业学术研究，要求不确定性说明和人工监督。未完成授权前不接入。若将来训练模型，相关输出要明确标注实验性、可能出错、需人工复核、未经进一步验证不得用于实际诊断。
- 在有权限的本机目录保存档案和授权记录。不得把图片、私人下载链接、身份信息或密钥写进公开仓库。两库均未包含在源码包中。

## TongueDx 申请用途草稿

仅在符合申请人实际研究计划时使用。请本人核对机构、用途与条款后提交。

We plan to use TongueDx for non-commercial academic research on reproducible annotation and human-supervised evaluation of tongue images in traditional Chinese medicine education. We intend to evaluate individual attributes such as tooth marks, fissures, thick coating and yellow coating. We will compare model predictions with reference annotations, measure uncertainty and examine disagreement under different imaging conditions. We will keep the dataset outside public code repositories and report aggregate findings. Any model output will be identified as experimental, may be inaccurate, and will require human review. We will not use the system for clinical diagnosis or treatment.

## 离线核验

~~~sh
python dataset_check.py tmc instance/datasets/shezhen_datasets1.zip
python dataset_check.py dx instance/datasets/TongueDx.zip --labels instance/datasets/labels.csv
~~~

示例中的 TongueDx 文件名仅作占位。当前核验器支持图片 ZIP 和 UTF-8 CSV，若 ZIP 内只有一个 CSV 可省略 --labels。按作者字段 id、image_path、TonguePale、TipSideRed、Spot、Ecchymosis、Crack、Toothmark、FurThick、FurYellow 检查，要求二值 0/1 和逐图唯一匹配。若实际下发格式不同，先核实字典后调整。图片 id 不能直接当受试者 id。TMC 核验器仅支持指定 Dryad 版本，统计常见目录中的图片分区、跨分区同文件摘要、classes.txt 与 YOLO 文本中含各编号的文件数。未适配的目录或标注格式需要人工复查。检查结果存入 instance/intake，不解压到源码目录，不写入教学病例或复核库。核验通过仅说明检查项已运行。两个适配器目前只用合成档案测试过。

## 外部验证计划

1. 确定授权和用途，核实标签定义、受试者分组与来源重叠。整理同人多图、增强副本、跨库重复、设备及中心信息。不能排除重复时明确报告限制。将训练、阈值校准和外部验证分开，先锁定模型与分析方案。
2. TMC 的目录说明列出训练 5594、验证 572、测试 553。以实际标注文件确认类别编号。检测标注不能直接充当全图苔色参考，尤其不能把未列灰苔解释为灰苔阴性。先双评独立确认整图标签，保留多标签与不确定项。对灰黑合并类另报原灰与黑的分项结果。
3. TongueDx 的黄苔、厚苔、齿痕和裂纹可分别开展对应属性评估。厚苔阴性不能直接解释为薄苔。裂纹存在与轻重是不同任务。仅统计有适用参考与对应模型输出的项目。不能用这个库直接测灰黑苔分类。
4. 对连续入组样本统计首选分类精确率、召回率、宏 F1、拒绝比例及复核工作量。灰黑富集样本单列召回率，不能用来估计自然人群精确率。按受试者聚类计算区间，记录缺失、排除和设备差异。不得在外测集调参后继续将其称为独立验证。
