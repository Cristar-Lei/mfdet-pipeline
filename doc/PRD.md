# 磁痕检验台 MFDet 产品需求文档（PRD）

> 文档版本：v1.0（MVP）  
> 文档日期：2026-12-22  
> 产品阶段：本地可运行演示 MVP  
> 文档状态：与当前实现一致，已完成真实页面演示、模型独立测试与接口验证

## 1. 文档信息

| 项目 | 内容 |
| --- | --- |
| 产品名称 | 磁痕检验台 MFDet（MFDet Inspection Workbench） |
| 产品形态 | Vue 3 检测工作台 + Flask REST API + ResNet-50 推理流水线 + Agent Runtime |
| 目标行业 | 轨道交通轴承磁粉检测（技术方案目标） |
| 当前验证数据 | NEU 钢材表面缺陷公开数据集，6 类 × 300 张 = 1800 张 |
| 核心用户 | 检验员、工艺/质量工程师、质量主管、算法与 MLOps 工程师、飞书协同用户 |
| 当前版本 | v1.0 本地演示 MVP |
| 关联文档 | [`README.md`](../README.md)、[`技术方案.pdf`](技术方案.pdf)、[`测试说明书.md`](测试说明书.md) |
| 演示资产 | [`demo_output/mfdet-promo.mp4`](../demo_output/mfdet-promo.mp4)、[`demo_output/screenshots/`](../demo_output/screenshots)（9 张 1080p 截图）、[`demo_output/project-cover.png`](../demo_output/project-cover.png) |

## 2. 产品概述

### 2.1 背景与问题

工业表面缺陷检测通常存在以下问题：

1. **结果不可追溯**：只给出一个缺陷名称或置信度，无法看到预处理、分类、严重程度、风险和校准过程。
2. **批量结果难整理**：检验图片分散，批量检测后缺少统一台账、单条追溯和可下载的完整报告。
3. **模型与规则割裂**：分类模型、严重程度规则、置信度校准和风险处置建议往往在不同工具中完成，难以形成统一结论。
4. **低置信度结果缺少兜底**：模型不确定时没有明确的质量门禁和人工复核提示。
5. **模型迭代缺少受控闭环**：训练、独立评估、激活、回滚和部署验证若靠人工脚本，容易遗漏评估证据或误覆盖现网模型。
6. **现场交互入口分散**：Web 工作台、飞书群和异步作业各自独立，缺少统一的 Agent 工具层。

### 2.2 产品定位

磁痕检验台 MFDet 定位为**可解释、可追溯、可复核的工业表面缺陷检测工作台**。

产品目标不是替代检验人员或行业标准判定，而是把一次检测过程沉淀为一条可核验的证据链：

```text
图像输入
  ↓
Gateway 数据接入
  ↓
Skill 1 预处理 → Gate 1 预处理质量门
  ↓
Skill 2 缺陷分类 → Gate 2 分类置信度门
  ↓
Skill 3 严重程度与风险 → Skill 4 置信度校准 → Skill 5 结果聚合
  ↓
Web 结论 / 证据链 / 批量报告 / Agent 工具 / 受控工具回调
```

当前 MVP 使用 NEU 钢材表面缺陷公开数据集验证方法链路。技术方案的最终场景是轨道交通轴承磁粉检测，真实轴承数据采集、标注、迁移训练与现场验收属于后续版本。

### 2.3 一句话价值

让检验人员用一张图像获得包含预处理证据、类别判断、严重程度、风险等级、校准置信度、质量门禁和处置建议的完整检测报告，并让批量检测和模型迭代全程可追溯。

## 3. 产品目标与边界

### 3.1 MVP 目标

| 编号 | 目标 | 衡量方式 |
| --- | --- | --- |
| G1 | 建立标准化的 Gateway → 5 Skills → 2 Gates 检测流水线 | 单图、Base64、批量接口均可调用，步骤结果完整返回 |
| G2 | 支持六类钢材表面缺陷分类 | `crazing`、`inclusion`、`patches`、`pitted_surface`、`scratches`、`rolled-in_scale` |
| G3 | 提供可解释的单图结论与证据链 | 页面展示原始/校准置信度、严重度、风险、门禁、耗时和中间步骤 |
| G4 | 支持批量图片与压缩包检测 | 6 类示例压缩包 6/6 成功，支持异步进度、单条展开与下载 |
| G5 | 形成可公开展示的演示资产 | 1080p 视频 1 条、截图 9 张、封面 2 种尺寸、README 与 PRD |
| G6 | 提供 Agent Runtime 与 MLOps 工具 | 11 个受控工具，支持训练、评估、激活、回滚、部署验证与检测 |
| G7 | 保持本地可运行与可复现 | 冒烟测试通过，独立测试集 270 张评估可复现，前端构建通过 |

### 3.2 非目标

当前版本明确不包含以下内容：

- 不提供真实轨道交通轴承磁粉检测产线的最终判定，不替代人工复核或行业标准。
- 不使用真实轴承磁粉检测图像训练模型；当前模型只验证 NEU 公开钢材表面缺陷数据。
- 不提供生产级缺陷框/像素级分割；当前没有定位模型，严重度评估在缺少 bbox 时会退化为整图范围。
- 不提供生产级账号体系、多租户隔离、权限审批、等保或工业现场安全认证。
- 不在本次演示中连接真实飞书租户；当前验证的是本地 Web、REST API 与 Agent Runtime 链路。
- 不保证 100% 测试集准确率可泛化到真实产线数据；公开数据集指标仅用于验证训练与评估链路。
- 不提供在线模型服务的自动扩缩容、分布式推理和高可用部署。

## 4. 用户与角色

| 角色 | 核心诉求 | 主要操作 |
| --- | --- | --- |
| 检验员 | 快速得到缺陷类别、严重度、风险和处置建议 | 上传单图或压缩包、查看结论、检查原图/预处理图、下载报告 |
| 工艺/质量工程师 | 了解模型依据，判断结果是否可信，安排复检或检修 | 查看证据链、门禁与不确定性标记、复核低置信度结果 |
| 质量主管 | 查看批量检测结果并留痕 | 查看批量结果、筛选高风险样本、追溯单条 JSON |
| 算法/MLOps 工程师 | 在不破坏现网模型的前提下迭代模型 | 创建训练 Job、独立评估、激活候选模型、回滚与部署验证 |
| 飞书协同用户（本地扩展） | 在群聊或单聊中直接提交图片/压缩包并得到结果卡片 | 通过本地私有 Codex Gateway 调用 `mfdet.pipeline_run` / `mfdet.pipeline_batch`；该组件不随公开仓库分发 |
| 评审/演示观众 | 快速理解产品能力和技术边界 | 观看视频、查看截图、阅读 README 与 PRD |

## 5. 核心场景

### 5.1 单张试片检测

检验员上传一张表面缺陷图像，系统完成预处理、分类、严重程度评估、置信度校准和结果聚合，输出：

- 最终缺陷类别及中文名称
- 原始置信度与校准后置信度
- 严重程度（轻微/中等/严重）
- 风险等级（低/中/高）
- 处置建议
- Gateway、预处理、分类、门禁、严重度、校准的完整证据
- 原图与预处理图像

### 5.2 批量检测与单条追溯

用户上传压缩包、多个文件或文件夹，系统自动解压、筛选支持格式并异步执行流水线。批量结果提供：

- 总处理数、成功数、失败数与失败原因
- 每张图片的类别、置信度、严重度、风险等级与耗时
- 单条展开查看原图、预处理图、完整 JSON 和下载入口
- 可复用的批量报告与飞书结果卡片 Markdown

### 5.3 低置信度与模型分歧复核

当分类置信度低于门禁阈值、ResNet 与 CLIP 结论不一致、预处理失败或严重缺陷出现时，系统通过 `uncertainty_flags` 和 `overall_status` 提示人工复核，而不是把不确定结果包装成确定结论。

### 5.4 模型迭代与受控上线

MLOps 工程师通过 Agent Runtime 启动候选模型训练和独立评估；只有满足准确率要求并由用户明确确认后，才允许激活候选模型。激活前会备份当前权重，激活后可执行部署验证；必要时可回滚。

### 5.5 飞书协同

本地私有工作区可集成飞书/Codex Gateway。用户只上传图片或压缩包时，网关可调用 `mfdet.pipeline_run` / `mfdet.pipeline_batch`，返回飞书结果卡片；批量任务可继续写入完整飞书文档。由于上游许可尚未确认，该组件不随公开仓库分发；公开版本可通过受控工具回调实现同类接入。

## 6. 产品范围与信息架构

### 6.1 功能地图

| 一级模块 | 当前能力 |
| --- | --- |
| 检测输入 | 单图、文件夹、多文件、ZIP/TAR/TAR.GZ/TGZ 压缩包、拖拽上传 |
| 检测流水线 | Gateway、5 个 Skill、2 个 Gate、规则严重度、置信度校准、结果聚合 |
| 单图工作台 | 试样预览、最终判定、证据链、质量门禁、处置建议 |
| 批量工作台 | 异步任务、进度、6 类示例结果、单条展开、原图/预处理图对比、下载 |
| 样本库 | `/api/gallery/sample` 随机返回 5 条样本与图像对比，支持 ZIP 下载 |
| Agent Runtime | 11 个受控工具、持久化 Job、训练/评估/激活/回滚/部署验证 |
| 平台网关 | `src/gateway/dingtalk/` 钉钉接口；飞书 / Codex Gateway 为本地可选组件，不随公开仓库分发 |
| 文档与演示 | 技术方案、测试说明、PRD、视频、截图、封面 |

### 6.2 Web 工作台布局

![工作台总览](../demo_output/screenshots/01-workbench.png)

页面采用三栏主工作区 + 下方证据区：

1. **左侧输入面板**：单图/文件夹选择、压缩包上传、模型选择、运行按钮。
2. **中间试样面板**：试样预览、批量数量提示、流水线步骤进度。
3. **右侧结论面板**：缺陷类别、校准置信度、严重程度、风险等级、不确定标记、处置建议。
4. **下方证据区**：样本库、检测证据、批量报告三个标签页。

### 6.3 处理架构

```text
Vue 3 工作台
   │  HTTP /api
   ▼
Flask API
   ├─ /api/pipeline            单图同步检测
   ├─ /api/pipeline/base64     Base64 单图检测
   ├─ /api/pipeline/batch      批量同步检测
   ├─ /api/pipeline/batch/async 批量异步任务
   ├─ /api/pipeline/task/<id>  查询异步任务
   ├─ /api/gallery/sample      样本库
   └─ /api/agent/*             Agent Runtime 与 Codex 工具回调
   │
   ▼
Pipeline: Gateway → Skill 1 → Gate 1 → Skill 2 → Gate 2 → Skill 3 → Skill 4 → Skill 5
   │
   ├─ ResNet-50 微调模型（主路径）
   ├─ CLIP ViT-B/32（可选对比/备选）
   └─ 规则严重度 + 温度缩放/先验修正 + 不确定性标记
```

## 7. 功能需求

### FR-01 输入接入与 Gateway

**目标**：接收不同来源的试片图像，统一校验格式、转 RGB、提取元数据，并在无效输入时阻断流水线。

**需求说明**

- 支持本地上传、Web 表单、Base64、飞书附件路径和批量压缩包输入。
- 支持图像格式：`.jpg`、`.jpeg`、`.png`、`.bmp`、`.tif`、`.tiff`。
- 支持压缩包格式：`.zip`、`.tar`、`.tar.gz`、`.tgz`。
- Gateway 使用 PIL 校验图像完整性，统一转为 RGB，记录文件名、来源、尺寸、通道数、格式和文件大小。
- 损坏图像或非图像输入必须返回 `valid=false` 和错误信息，后续步骤不再执行。
- 批量接口需跳过路径穿越条目（例如包含 `..` 的文件）并过滤不支持的文件格式。

**验收标准**

- 正常 JPEG/PNG 可通过 Gateway，RGBA PNG 转为 RGB 后通过。
- 任意二进制伪装图像返回 `gateway_failed`。
- Base64、Web 上传、压缩包批量均可跑通。

### FR-02 五阶段 Skills 与双质量门

**目标**：将检测过程拆成可观察、可降级、可留痕的标准化步骤。

| 阶段 | 实现内容 | 输出 |
| --- | --- | --- |
| Skill 1 预处理 | 解码 → 裁切 → CLAHE 增强 → 尺寸/DPI 归一化 | 预处理状态、原图/处理后尺寸、耗时、错误 |
| Gate 1 | 检查预处理状态是否为 `success` 或 `partial` | 通过/未通过 |
| Skill 2 分类 | ResNet-50 微调分类；可选 CLIP 零样本对比 | 类别、置信度、六类概率、模型对比 |
| Gate 2 | 主模型置信度是否大于 0.5 | 通过/未通过、置信度、阈值 |
| Skill 3 严重度 | 按缺陷类型和 bbox 面积占比判定严重度、风险与建议 | `minor`/`moderate`/`severe`、`low`/`medium`/`high` |
| Skill 4 校准 | 温度缩放（默认 T=1.5）+ 类别先验修正 + 低置信度标记 | 原始/校准置信度、校准说明 |
| Skill 5 聚合 | 多模型结果整合、门禁整合、不确定性标记、最终报告 | 结构化 JSON 与可读报告 |

**验收标准**

- 单个 Skill 失败时流水线可降级并记录错误，不返回空响应。
- 任一图像均保留 `steps` 中间证据，便于前端和报告展示。
- 单图检测与批量检测使用同一套核心流水线逻辑。

### FR-03 单图检测与结论展示

![单图检测结果](../demo_output/screenshots/03-single-result.png)

**需求说明**

- 展示最终缺陷类别（中文 + 英文代码）。
- 展示校准置信度和置信度刻度条。
- 展示严重程度、风险等级、流程状态和不确定标记数量。
- 展示处置建议和检测编号。
- 在试样区展示原图、尺寸、文件大小和处理后状态。
- 检测过程展示 Gateway、预处理、Gate 1、分类、Gate 2、严重度、校准、聚合的步骤进度。

**验收标准**

- 上传 `src/tests/data/crazing_92.jpg` 能输出 `crazing`（裂纹），并展示完整结论和证据。
- 页面结论与 API 返回字段一致。
- 检测失败时展示明确错误，不残留旧结果。

### FR-04 证据链与流程审计

![检测证据与流程审计](../demo_output/screenshots/04-evidence-panel.png)

**需求说明**

- 展示 Gateway 识别出的文件信息、尺寸、来源、格式。
- 展示原始置信度、校准后置信度、分类方法。
- 展示 ResNet/CLIP 模型对比和一致性判断。
- 展示 Gate 1、Gate 2 结果与阈值。
- 展示预处理耗时、流水线总耗时、预处理步骤与校准说明。
- 展示不确定标记列表，支持人工判断是否需要复核。

**验收标准**

- 证据区字段与 `/api/pipeline` 返回的 `steps` 和报告字段一致。
- 门禁失败或模型分歧时有可识别标记。
- 同一批次每条结果均保留独立 JSON 证据。

### FR-05 样本库与图像对比

![样本库与图像对比](../demo_output/screenshots/05-sample-library.png)

**需求说明**

- 从源图像目录随机抽取 5 张图像运行流水线。
- 返回结构化 JSON 样本，去掉大体积 base64 字段后再展示。
- 返回原图和预处理图的 base64，支持并排对比。
- 服务端缓存 5 分钟，避免每次刷新重复推理。
- 支持将样本打包为 ZIP 下载。

**验收标准**

- `/api/gallery/sample` 可返回 5 条样本与 5 组图像对比。
- 前端可展示 JSON 摘要、类别、严重度和原图/预处理图。
- 下载接口在样本库非空时返回 ZIP。

### FR-06 批量检测与单条追溯

![批量检测结果](../demo_output/screenshots/07-batch-results.png)

**需求说明**

- 前端将多文件、文件夹或压缩包提交到 `/api/pipeline/batch/async`。
- 后端异步执行并返回 `task_id`，前端轮询 `/api/pipeline/task/<task_id>` 显示进度。
- 批量结果展示总数、成功数、失败数和每张图片的类别、置信度、严重度、风险等级与耗时。
- 点击单条记录可展开原图、预处理图、完整 JSON 和下载入口。
- 批量报告卡片最多展示重点样本，完整文档保留全部图片结果。
- 上传大小限制：Flask 请求最大 200 MB；Agent 批量单个压缩包默认 30 MB、最多 200 张图像、单个图像默认 20 MB。

**验收标准**

- 6 类缺陷各 1 张的测试压缩包 6/6 处理成功。
- 批量任务状态可从进行中变为 `completed`。
- 单条展开数据与批量返回结果一致，下载链接可用。

### FR-07 报告与飞书输出

**需求说明**

- 单图结果生成包含基础结果、严重程度与风险、分类概率、模型对比、图像与预处理、质量门禁与不确定性的 Markdown 卡片。
- 批量结果生成汇总卡片和完整 Markdown 文档；文档按每 20 条分块生成总览表。
- `mfdet.pipeline_run` 与 `mfdet.pipeline_batch` 返回 `card_markdown`，供本地网关或调用方直接作为结果卡片正文。
- 批量任务可生成 `document_markdown_path` 与 `document_title`，由本地飞书网关（若启用）写入云文档；失败时仍返回完整卡片并说明失败原因。
- 卡片大小受 `MAX_CARD_BYTES` 限制，防止超出飞书消息限制。

**验收标准**

- 单图卡片包含必需章节和置信度字段。
- 批量卡片有界，完整文档包含全部图片。
- 结果文字明确标识“辅助检测依据”，不将模型结论表述为最终质量放行结论。

### FR-08 Agent Runtime 与受控工具

![API 与 Agent Runtime 状态](../demo_output/screenshots/09-agent-runtime-api.png)

**需求说明**

- 提供 11 个受控工具：`mfdet.status`、`mfdet.models_list`、`mfdet.jobs_list`、`mfdet.jobs_get`、`mfdet.training_start`、`mfdet.evaluation_start`、`mfdet.deployment_verify`、`mfdet.model_activate`、`mfdet.deployment_rollback`、`mfdet.pipeline_run`、`mfdet.pipeline_batch`。
- 工具参数采用 JSON Schema 校验，拒绝未声明参数（如身份伪造字段、Shell 命令字段）。
- 训练、评估等长任务异步执行，返回 `job_id`，状态持久化到 `.mfdet/agent/jobs/`。
- 作业状态包含 `queued`、`running`、`completed`、`failed`、`cancelled`。
- 模型激活、回滚等高风险工具必须传 `confirm=true`，并在激活前备份现网权重。
- 检测工具只允许读取允许根目录内的图像/压缩包路径，拒绝路径穿越。

**验收标准**

- `/api/agent/status` 返回运行时、活动模型、前端构建状态、Job 统计与工具列表。
- `/api/agent/tools` 返回 11 个工具定义与输入 schema。
- 缺少确认、越界路径、非法参数均返回失败结果，不产生副作用。

### FR-09 模型训练、评估与部署闭环

**需求说明**

- 训练：`mfdet.training_start` 启动 ResNet-50 微调，支持 `epochs`、`batch_size`、`learning_rate`、`pretrained`、`seed`。
- 评估：`mfdet.evaluation_start` 在独立 manifest 上评估，输出 accuracy、macro precision/recall/F1、各类别指标和混淆矩阵。
- 激活：`mfdet.model_activate` 核验候选 checkpoint 与评估报告、比较准确率、备份现网模型后热切换。
- 验证：`mfdet.deployment_verify` 验证活动模型、前端构建和一次真实推理。
- 回滚：`mfdet.deployment_rollback` 恢复备份并复验。

**验收标准**

- 训练与评估 Job 不阻塞主服务。
- 评估报告包含 checkpoint SHA-256，可与候选模型对应。
- 激活/回滚前必须确认，失败时不破坏现网权重。
- 部署验证覆盖模型、前端和真实推理三项。

## 8. 数据与模型设计

### 8.1 数据集

| 项目 | 内容 |
| --- | --- |
| 当前数据集 | NEU 钢材表面缺陷公开数据集 |
| 总样本 | 1800 张，6 类 × 300 张，200×200 RGB JPEG |
| 训练 / 验证 / 测试 | 1260 / 270 / 270 |
| 类别 | `crazing`（裂纹）、`inclusion`（夹杂物）、`patches`（表面补丁）、`pitted_surface`（点蚀面）、`scratches`（划痕）、`rolled-in_scale`（轧入氧化皮） |
| 本次演示输入 | `src/tests/data/crazing_92.jpg`、`src/model/min_model/data/origin/`、`demo_output/input/mfdet-batch-sample.zip` |
| 原始图像与标注 | `src/model/min_model/data/origin/`、`Annotation/`、`manifest/` |

### 8.2 模型与训练

- 主模型：ResNet-50，替换分类头为 `Dropout(0.5) + Linear(2048, 6)`。
- 输入预处理：Resize 224×224、ToTensor、ImageNet 标准化。
- 当前活动 checkpoint：`src/model/min_model/data/checkpoints/resnet50_best.pth`，大小约 90.0 MB（94,401,315 字节）。
- 训练记录：`train_history.json` 包含 50 个 epoch 的训练/验证记录，历史最佳验证准确率达到 100%。
- 训练入口：`python -m src.model.min_model.train_resnet`。
- 独立评估入口：`python -m src.model.min_model.evaluate_resnet`。

### 8.3 独立测试集评估结果

当前 checkpoint 在 270 张独立测试集上的实测结果：

| 指标 | 结果 |
| --- | --- |
| 样本数 | 270 |
| Accuracy | 1.0000 |
| Macro Precision | 1.0000 |
| Macro Recall | 1.0000 |
| Macro F1 | 1.0000 |
| 推理设备 | CPU |
| Batch Size | 32 |
| 总耗时 | 46,417.73 ms（约 46.4 秒） |
| checkpoint SHA-256 | `dae05f9b8a754603d3233cfb2ae54cba8e81cc44238f43da6cf06461c097820b` |

各类别支持数：

| 类别 | 支持数 | Precision | Recall | F1 |
| --- | ---: | ---: | ---: | ---: |
| `crazing` | 46 | 1.0 | 1.0 | 1.0 |
| `inclusion` | 44 | 1.0 | 1.0 | 1.0 |
| `patches` | 37 | 1.0 | 1.0 | 1.0 |
| `pitted_surface` | 38 | 1.0 | 1.0 | 1.0 |
| `scratches` | 54 | 1.0 | 1.0 | 1.0 |
| `rolled-in_scale` | 51 | 1.0 | 1.0 | 1.0 |

> 说明：以上结果仅代表 NEU 公开数据集当前测试划分，不代表真实轴承磁粉检测产线分布，也不构成泛化能力或现场验收结论。

### 8.4 严重程度与风险规则

Skill 3 使用规则引擎：先计算所有 bbox 面积占图像总面积的比例，再按缺陷类型阈值判定严重程度；风险等级由缺陷类型固有风险和严重程度叠加得到。

| 缺陷类型 | 固有风险 | 轻微 → 中等阈值 | 中等 → 严重阈值 |
| --- | --- | ---: | ---: |
| `crazing` | medium | 0.15 | 0.35 |
| `inclusion` | high | 0.10 | 0.30 |
| `patches` | low | 0.20 | 0.45 |
| `pitted_surface` | high | 0.10 | 0.30 |
| `scratches` | medium | 0.15 | 0.40 |
| `rolled-in_scale` | medium | 0.20 | 0.40 |

当前限制：分类模型只输出类别，不输出缺陷框；流水线无 bbox 时默认使用整图作为 bbox，因此面积占比为 1.0，严重度倾向为 `severe`。这是当前 MVP 的重要技术边界，后续需接入缺陷检测/分割模型或人工 bbox 输入。

### 8.5 置信度校准与不确定性

- 校准方式：温度缩放（默认 T=1.5）+ 类别先验修正（当前六类均匀先验）。
- 低置信度阈值：`< 0.6` 标记为不确定；`< 0.3` 标记为非常不确定。
- Gate 2 阈值：主模型置信度 `> 0.5`。
- 聚合状态：
  - `completed_high_confidence`：Gate 2 通过且置信度 > 0.8
  - `completed_medium_confidence`：置信度 > 0.5
  - `needs_review`：低于以上条件或存在关键不确定性
- `uncertainty_flags` 包含：低分类置信度、模型分歧、Gate 1 失败、Gate 2 失败、严重缺陷、聚合降级等。

## 9. API 与数据持久化设计

### 9.1 REST API

| 方法 | 路径 | 用途 |
| --- | --- | --- |
| `GET` | `/api/health` | 健康检查、服务名、前端构建状态 |
| `POST` | `/api/pipeline` | 单张图片检测 |
| `POST` | `/api/pipeline/base64` | Base64 图片检测 |
| `POST` | `/api/pipeline/batch` | 批量图片/压缩包同步检测 |
| `POST` | `/api/pipeline/batch/async` | 提交大量级异步批量任务 |
| `GET` | `/api/pipeline/task/<task_id>` | 查询异步任务进度与结果 |
| `GET` | `/api/batch/item/<id>/<index>` | 读取批量单项图像 |
| `GET` | `/api/gallery/sample` | 加载 5 条样本库结果与图像对比 |
| `GET` | `/api/download/gallery/zip` | 下载样本库 ZIP |
| `POST` | `/api/orchestrator` | 可选 LLM 编排器 |
| `GET` | `/api/orchestrator/status` | 编排器状态 |
| `GET` | `/api/agent/status` | Agent Runtime 状态 |
| `GET` | `/api/agent/tools` | 工具定义与输入 schema |
| `GET` | `/api/agent/jobs` | 最近异步 Job |
| `GET` | `/api/agent/jobs/<job_id>` | Job 进度、结果与日志 |
| `POST` | `/api/agent/invoke` | 直接调用 Agent 工具 |
| `POST` | `/api/agent/codex/tool-call` | 受控工具回调 |

### 9.2 Agent 工具

| 工具 | 用途 | 关键参数 |
| --- | --- | --- |
| `mfdet.status` | 运行状态、活动模型与工具列表 | 无 |
| `mfdet.models_list` | 模型 checkpoint 与评估历史 | 无 |
| `mfdet.jobs_list` | 最近异步 Job | `limit` |
| `mfdet.jobs_get` | 单 Job 进度、结果与日志 | `job_id`、`log_lines` |
| `mfdet.training_start` | 启动 ResNet-50 微调 | `epochs`、`batch_size`、`learning_rate`、`pretrained`、`seed` |
| `mfdet.evaluation_start` | 独立测试集评估 | `checkpoint`、`manifest`、`batch_size` |
| `mfdet.deployment_verify` | 验证活动模型、前端与一次真实推理 | 无 |
| `mfdet.model_activate` | 确认后激活候选模型 | `checkpoint`、`confirm`、`report`、`min_accuracy` |
| `mfdet.deployment_rollback` | 确认后回滚部署 | `backup`、`confirm` |
| `mfdet.pipeline_run` | 单图检测并返回飞书卡片 Markdown | `image_path` / `image_base64`、`method` |
| `mfdet.pipeline_batch` | 批量检测并返回汇总卡片与报告 | `archive_path` / `image_paths`、`max_images`、`method` |

### 9.3 持久化数据

| 路径 | 内容 |
| --- | --- |
| `.mfdet/agent/jobs/<job_id>.json` | Agent Job 状态、参数、结果、错误、进度、PID |
| `.mfdet/agent/logs/<job_id>.log` | 异步 Job 日志 |
| `.mfdet/agent/reports/` | 评估报告与检测报告 |
| `.mfdet/agent/deployments/` | 部署与激活记录 |
| `.mfdet/agent/backups/` | 模型激活/回滚前备份 |
| `.mfdet/cache/batches/` | 批量检测结果缓存（默认 TTL 1 小时） |
| `src/model/min_model/data/checkpoints/` | 活动模型与训练记录 |
| `src/model/min_model/data/manifest/` | 训练/验证/测试清单与类别映射 |

Job JSON 使用临时文件 + `os.replace` 原子写入，服务重启时可将中断的 `queued/running` Job 标记为失败，避免状态悬挂。

## 10. 非功能需求

### 10.1 可解释性

- 所有结论必须保留 Gateway、预处理、分类、门禁、严重度、校准和聚合结果。
- 页面必须同时展示原始置信度与校准后置信度。
- 模型分歧、低置信度和严重缺陷必须显式标记。
- 任何面向用户的报告都需注明“辅助检测依据，不替代人工复核”。

### 10.2 安全与受控

- Agent 工具拒绝未声明的身份字段、Shell 命令字段和越界路径参数。
- 模型激活、模型回滚必须传 `confirm=true`，并先备份现网 checkpoint。
- 压缩包解压过滤 `..` 路径穿越条目和不支持格式。
- 不在日志、报告或 README 中写入 `.env`、API Key、数据库密码、飞书 Secret 或 Codex 登录凭据。
- 模型训练、激活、回滚不通过任意 Shell 执行，必须走 Agent Runtime 工具。

### 10.3 性能与容量

- 单图在 CPU 环境下可完成推理；当前测试依赖环境为 PyTorch 2.6 CPU + TorchVision 0.21。
- 270 张独立测试集批量推理约 46.4 秒（CPU，batch size 32）。
- Flask 单次请求最大 200 MB。
- 飞书 Agent 附件默认限制：压缩包单次约 30 MB、最多 200 张图像、单张图像默认 20 MB、解压总大小默认 256 MB。
- 画廊接口缓存 5 分钟，减少重复推理。

### 10.4 可用性与降级

- Skill 1 裁切/增强/归一化失败可继续，记录 `partial` 状态。
- Skill 2 主模型不可用时可使用 CLIP 备选或低置信度降级，并标记不确定。
- 聚合阶段异常时生成最小可用报告并标记 `aggregation_fallback`。
- 批量任务单张失败不影响其他图片，失败原因保留在失败列表。

### 10.5 部署与运行

- 支持 Python 直接启动：`python start_web.py`。
- 支持 Docker 多阶段构建与 Compose 启动（见 README）。
- 前端可通过 `npm run build` 构建到 `src/frontend/dist/`，由 Flask 托管。
- 支持通过 `.env` 配置端口、模型源、飞书与网关参数；`.env` 不提交 Git。

## 11. 验证与测试结果

### 11.1 本次实际验证

| 验证项 | 结果 |
| --- | --- |
| 前端类型检查与构建 | `npm run build` 通过（Vue + TypeScript + Vite，27 个模块） |
| Python 冒烟测试 | `smoke_test.py` 通过；`crazing_1.jpg` 预测为 `crazing`，置信度 100.0% |
| 独立测试集评估 | 270 张，Accuracy / Macro F1 = 1.0，CPU 约 46.4 秒 |
| Web 单图测试 | `src/tests/data/crazing_92.jpg` 预测 `crazing`，校准置信度 100%，严重度严重、高风险 |
| Web 批量测试 | 6 类各 1 张，6/6 成功，可展开单条结果并下载 |
| 样本库接口 | `/api/gallery/sample` 返回 5 条结构化结果与 5 组原图/预处理图 |
| Agent Runtime 状态 | `/api/agent/status` 返回 11 个工具、活动模型约 90 MB、前端已构建 |
| pytest 测试套件 | 11 passed，1 failed |
| 演示视频 | 1920×1080，H.264，39.96 秒，约 6.0 MB |
| 截图集 | 9 张 1920×1080 PNG（含 1 张实时 API 运行证据图） |
| 封面图 | 2560×1440 PNG + 1280×720 JPG |

### 11.2 已知测试问题

现有测试 `src/tests/test_reporting.py::ReportingTest::test_single_card_contains_detailed_analysis_sections` 失败。原因是测试期望文案“类别概率”，当前实现输出“分类概率”。该问题不影响当前推理链路、页面结论和本演示材料，本次未修改业务实现。

### 11.3 未在本机验证的内容

- 未连接真实飞书租户和真实 Codex App Server，飞书结果卡片与文档回写仅完成代码链路检查。
- 未执行 Docker 镜像完整构建与容器端到端验证。
- 未在真实轨道交通轴承磁粉检测图像上训练或评估模型。

## 12. 风险、限制与版本规划

### 12.1 主要风险与限制

| 风险 | 影响 | 当前应对 |
| --- | --- | --- |
| 公开数据集与真实轴承数据存在域差异 | 100% 测试准确率不能代表产线效果 | 在 README/PRD/视频中明确标注数据边界；下一阶段采集真实数据重训 |
| 缺少缺陷定位模型 | 严重度在无 bbox 时默认整图，倾向严重 | 明确标注限制；下一阶段接入检测/分割模型或人工框选 |
| CLIP 零样本能力有限 | 仅作可选对比，可能产生分歧 | 默认使用 ResNet-50；保留模型分歧标记 |
| 置信度校准未使用真实生产验证集 | 校准参数可能不适合新场景 | 使用真实数据重新拟合温度参数和类别先验 |
| 飞书与 Docker 未端到端验证 | 交付到生产环境仍需联调 | 提供网关代码与部署脚本；上线前执行真实环境验收 |
| 缺少权限与审计账号体系 | 不满足生产级合规要求 | 当前定位 MVP；生产版增加登录、角色、操作审计和部署隔离 |

### 12.2 版本规划

**P0（当前 MVP 已具备）**

- 六类 ResNet-50 分类、五阶段 Skills、双质量门、证据链、批量检测、Agent Runtime、演示资产。

**P1（下一阶段）**

- 接入真实轨道交通轴承磁粉检测图像与标注规范。
- 增加缺陷框/分割模型，替换整图 bbox 退化逻辑。
- 使用真实验证集重新校准温度参数与风险阈值。
- 完善飞书群与单聊端到端验证、报告回写和权限控制。
- 修复历史报告文案断言，补充前端与流水线端到端测试。

**P2（产品化）**

- 增加检验任务、复检、人工复核与质量放行工作流。
- 接入企业账号、RBAC、操作审计与数据脱敏。
- 支持模型版本管理、灰度发布、监控与 drift 告警。
- 支持 GPU 推理、批量任务队列与分布式部署。
- 对接 MES/QMS/LIMS 等工业质量系统。

## 13. 附录

### 13.1 目录结构

```text
.
├─ src/
│  ├─ frontend/                 # Vue 3 + TypeScript + Vite 前端
│  ├─ server/                   # Flask API 与前端托管
│  ├─ tools/
│  │  ├─ skills/                # Gateway + 5 Skills + 2 Gates
│  │  └─ agent/                 # Agent Runtime、Job、报告与 MLOps 工具
│  ├─ model/min_model/          # ResNet-50 训练、评估、模型与数据
│  ├─ gateway/                  # 钉钉接口（codex-gateway 为本地可选组件，不入公开库）
│  └─ tests/                    # 单元测试与测试数据
├─ demo_output/                 # 视频、截图与封面
├─ doc/                         # 本文件、技术方案、测试说明、配置指南与排期资料
├─ scripts/
│  ├─ demo/                     # 演示录制与封面渲染
│  ├─ ops/                      # Docker、部署与 wheel 脚本
│  └─ planning/                 # 排期表生成脚本
├─ wheels/                      # 离线 PyTorch wheel 目录（*.whl 不提交）
├─ Dockerfile
├─ compose.yaml
├─ start_web.py                 # Python 直接启动入口
├─ start_bot.py                 # 钉钉机器人启动入口
├─ requirements.txt
├─ requirements-docker.txt
└─ README.md                    # GitHub 项目说明
```

### 13.2 演示资产

- 宣传演示视频：[`demo_output/mfdet-promo.mp4`](../demo_output/mfdet-promo.mp4)
- 界面截图：[`demo_output/screenshots/`](../demo_output/screenshots)
- 宣传封面：[`demo_output/project-cover.png`](../demo_output/project-cover.png)
- 技术方案：[`技术方案.pdf`](技术方案.pdf)
- 测试说明书：[`测试说明书.md`](测试说明书.md)
