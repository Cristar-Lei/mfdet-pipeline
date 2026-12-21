# 可用工具

## Skill 1: 图像预处理 (skill1_preprocess)
- 功能：解码→裁切→CLAHE增强→DPI归一化
- 输入：原始图像字节
- 输出：处理后的numpy数组
- 依赖：Gateway

## Skill 2: 缺陷分类 (skill2_classify)
- 功能：ResNet-50微调（准确率>99%）或CLIP零样本分类
- 输入：预处理后的图像
- 输出：缺陷类别、置信度、概率分布
- 支持6类缺陷：crazing, inclusion, patches, pitted_surface, scratches, rolled-in_scale

## Skill 3: 严重程度评估 (skill3_severity)
- 功能：基于缺陷面积占比和类型评估严重程度
- 输入：分类结果
- 输出：severity(minor/moderate/severe), risk_level(low/medium/high)
- 可与Skill4并行执行

## Skill 4: 置信度校准 (skill4_calibration)
- 功能：温度缩放+类别先验修正
- 输入：分类概率
- 输出：校准后的置信度
- 可与Skill3并行执行

## Skill 5: 结果聚合 (skill5_aggregation)
- 功能：多模型投票+不确定性标记+报告生成
- 输入：所有Skill结果
- 输出：FinalReport结构化报告
- 依赖：Skill2, Skill3, Skill4

## Gateway: 数据接入
- 功能：验证图像格式、解析元数据、提取属性
- 输入：原始图像字节
- 输出：GatewayOutput标准化数据
