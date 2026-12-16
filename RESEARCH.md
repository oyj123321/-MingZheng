# 明证 0.5 · 科研评测与标注手册

本版用于方法探索。病例工作台与盲评库仅录入虚构素材。离线脚本从单独目录读取公开研究资料，不往工作台写入病例。不要录入真实个人资料。模型训练集与公开样本是否重叠、不同文件是否来自同一对象均未确认。本轮按图像文件或短语统计，不能推断独立受试者的表现，不能用于诊疗。

## 数据与归属

| 来源 | 本次处理 | 许可及限制 |
| --- | --- | --- |
| Zonghai Huang、Chuanbiao Wen、Haibei Song，[TongueImage v1](https://doi.org/10.17632/ch5j8c8vg3.1)，Mendeley Data，2023 | 仅使用 test 与 test label 的 117 对同名 PNG，阈值化与分割对比 | [CC BY-NC 3.0](https://creativecommons.org/licenses/by-nc/3.0/)，仅非商业研究，参考标注人员信息未核实 |
| jack chen，[tongue](https://doi.org/10.5281/zenodo.20970467)，Zenodo，原包列出 [scasmt5 / oblidah v1](https://universe.roboflow.com/scasmt5/oblidah/dataset/1) | 对测试目录的检测标签重新映射，测试全图苔色分类 | [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)，不假设标签经专家复核 |
| [MTCMB 项目组及作者清单](https://doi.org/10.5281/zenodo.20465629)，Zenodo | TCMeEE 的 Symptoms 参考字段，提取原文中出现的片段并派生话题 | [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)，原发布方未提供本项目八类话题金标准 |
| 明证自行编写的虚构短句 | 每类 5 句，独立展示 | 仅用于功能回归 |

三套外部资料均保留原始文件，无训练或对外分发。工作台不展示其原文或图像。原材料的来源、标注质量及使用条件仍需正式研究团队核实。模型另见 [MODEL.md](MODEL.md)。

其余候选未用于计算。[TongueDx](https://github.com/tonguedx/tonguedx) 需申请，[TongueAtlas-4K](https://doi.org/10.5281/zenodo.17557646) 文件受限，[Dryad TMC-Tongue](https://doi.org/10.5061/dryad.1c59zw48r) 本次未能下载。[颜色五维标签集](https://huggingface.co/datasets/TongueProjectTCM/color-classification-opensource) 未核实标签顺序。MTCMB 的 CHGD 为对话到病历生成，不直接提供逐句八分类参考。

## 复现

先按 MODEL.md 安装两个颜色权重、TOM 和 Qwen。按数据许可选择下载范围，可将 all 换为 segmentation、coating 或 text。输入包约 347 MB，下载和分析均验 SHA-256。也可从上表分别手动下载对应文件并按下列文件名放入 instance/datasets。下载失败时请保留原始压缩包，不要重新打包。

~~~sh
python fetch_research.py all
python benchmark.py --images instance/datasets/tongue-study.zip --stability instance/datasets/tongue-study.zip
python coating.py instance/datasets/images.zip
python topics.py --public instance/datasets/4.TCMeEE.jsonl
python app.py
~~~

仅跑虚构短句可执行 python topics.py。评测脚本支持 --out 自定结果目录，默认逐项替换 instance/research 下的同名 JSON。先备份前次结果，再做新实验。应用从数据库同目录的 research 文件夹读取，使用 MZ_DB 时需相应设置 --out。打开 http://127.0.0.1:5182/#research 查看，重新进入页面即可刷新。数据库目录与评测目录均限可信本机文件。

每项报告记录生成时间、环境版本、模型标识、文件摘要、统计和匿名序号。图像编号对应测试文件名排序后的序号，症状编号按入选顺序。文件摘要受换行符影响。全部 JSON 包含所有任务和本机盲评汇总。逐项 CSV 包含参考、预测或分割指标，问诊同时包含词表基线。打印全部报告可保存为 PDF。没有任何真实教师试验数据时盲评显示空状态。

## 预先固定的统计方法

1. 分割沿用 0.4 的 TOM-S 流程。保持原尺寸，参考灰度 ≥128 算前景。Dice 为两倍交集像素除以两者前景像素数之和，IoU 为交集除以并集。主分析按图取平均，质量筛选失败记零。另报通过率、通过后平均和拒绝原因。未用测试图调阈值。
2. 选区敏感性使用同一原图，分别按参考掩膜与模型掩膜取外接框、轮廓外置黑。只比较双侧都输出时的首选颜色。该数据没有颜色参考标签，一致率不等于准确率。
3. 苔色按包内 data.yaml，0 灰与 1 黑映射为灰黑，2 黄，4 白。排除 3 normal、5 ungu 和非单标注文件。以单目标类别近似整图参考，不使用检测框。与全猜白色的简单对照比较。不能据此报告舌色准确率。
4. 问诊用 topics.py 的固定规则拆分参考症状，按病例内逐字去重、原文出现、且仅映射一个主题纳入。规则基于本批数据探索得到，未做独立验证。只评价已知短语的话题归类，不衡量自由文本抽取、完整病历理解、否定识别或证型。词表只接受唯一类别，缺失或多类按未定处理。短语在不同医案中可重复。
5. 混淆矩阵行为参考、列为预测，未定计错。精确率按预测数，召回率按参考数，F1 按两倍命中数除以预测数与参考数之和，宏平均取实际有参考样本的类。分母为零显示横线。校准实验另见 MODEL.md。

## 教师盲评规范与后续对照

- 组织者先固定入排标准、样本量依据、来源、模型版本、分组和主要终点。同一对象所有变体只入一组，先划分再评审。更换模型或标注规约请另建库。禁止利用留出结果反复调参。
- 本机注册独立教师代号和练习密码，每票重新核对。旧代号需先注册，既有投票保留。代号为自助注册，无法核验真实身份、资质或是否同一人。密码以单向校验值保存。工作台其他功能仍为单机共享。不要把服务开放到公网。
- 使用同一显示条件，统一图像裁剪与照明要求。首两位教师分别看同一张图，独立选择舌色与苔色。看不清或超出类别选无法判断。提交前不得查看他人意见、模型输出或讨论。组合不一致或不明确时请第三位老师独立判读。两份完全相同的明确组合构成参考，其余排除并留在队列。
- 按首两位教师的固定组合计算分项原始一致率与 Cohen κ，单项缺失时剔除该项，第三票不进入一致性计算。κ=(观察一致率−随机期望一致率)/(1−随机期望一致率)，随机期望取双方各类别边际比例乘积之和。仅已锁定且完成分类的留出组进入本机颜色矩阵，观察排除和未完成样本的选择偏差。
- 教学效率实验另行组织。建议随机分配人工先或辅助先、平衡案例难度、预设间隔控制记忆效应，保留未完成记录。主要比较配对用时，另看遗漏及核对率。当前计时由操作者控制，未实施正式随机试验。多模态融合的消融实验需同源配对资料与独立参考标签，本版未测。

## 验证命令

~~~sh
python -m unittest
python smoke.py
python report_smoke.py
~~~

浏览器验证需安装 Playwright 和 Chromium。设置 MZ_INFER=yes 与 MZ_FULL=yes 可在 smoke.py 里实际运行模型。report_smoke.py 需要五个离线结果文件，在临时库中测试视图、CSV 和打印，设置 MZ_PDF 可输出无真实盲评记录的演示报告。
