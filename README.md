# 磁痕检验台 MFDet

> 可解释、可追溯的工业表面缺陷检测工作台：一张图像，五阶段 Skills，两道质量门，一份可追溯的检测报告。

<p align="center">
  <img src="https://img.shields.io/badge/Vue_3-42B883?logo=vue.js&logoColor=white" alt="Vue 3">
  <img src="https://img.shields.io/badge/TypeScript-3178C6?logo=typescript&logoColor=white" alt="TypeScript">
  <img src="https://img.shields.io/badge/Flask-3.x-000000?logo=flask&logoColor=white" alt="Flask">
  <img src="https://img.shields.io/badge/PyTorch-2.6_CPU-EE4C2C?logo=pytorch&logoColor=white" alt="PyTorch">
  <img src="https://img.shields.io/badge/ResNet--50-6_Classes-0F8E86" alt="ResNet-50">
  <img src="https://img.shields.io/badge/Agent_Runtime-11_Tools-F0BD72" alt="Agent Runtime">
</p>


<p align="center">
  <a href="demo_output/mfdet-promo.mp4">
    <img src="demo_output/project-cover.png" alt="点击播放磁痕检验台宣传演示视频" width="100%">
  </a>
</p>
<p align="center">
  <a href="demo_output/mfdet-promo.mp4"><b>▶ 播放宣传演示视频（MP4，1080p，约 2 分 45 秒）</b></a>
</p>

产品需求文档：[`doc/PRD.md`](doc/PRD.md)

## 项目简介

磁痕检验台 MFDet 是一个基于 Vue 3、Flask 与 ResNet-50 的工业表面缺陷检测工作台。项目把「图像接入 → 预处理 → 缺陷分类 → 严重程度与风险 → 置信度校准 → 结果聚合 → 批量报告 → Agent 调度」串成完整链路，每一步都有结构化证据，可查看、可复核、可追溯。

- **完整证据链**：Gateway、5 个 Skill、2 个质量门、规则严重度、置信度校准与聚合结果均保留。
- **单图与批量**：支持单图、多文件、文件夹和 ZIP/TAR/TAR.GZ/TGZ 压缩包，批量任务支持异步进度、单条展开与下载。
- **可解释结论**：展示原始置信度、校准置信度、模型对比、严重程度、风险等级、质量门禁与不确定性标记。
- **Agent Runtime**：内置 11 个受控 MLOps 与检测工具，支持训练、独立评估、激活、回滚、部署验证和飞书网关回调。
- **可运行演示资产**：仓库包含 H.264/WebM 实操视频、9 张 1080p 截图、封面图、PRD 与个人主页介绍。

> **当前数据边界**：当前模型使用 NEU 钢材表面缺陷公开数据集（6 类 × 300 张）验证方法链路，不是真实轨道交通轴承磁粉检测产线模型。检测结果仅作为辅助依据，不替代人工复核或行业标准判定。

## 快速启动与测试

Windows 下可直接双击根目录脚本：

- `一键启动.cmd`：检查 Docker、构建并启动服务、等待健康检查通过后自动打开工作台。
- `一键可视化配置.cmd`：打开图形化配置中心，管理端口、模型、网关、镜像源、密钥和 Docker 重启。

完整验收步骤、示例图片、批量压缩包和失败排查见 [快速测试指南](doc/快速测试指南.md)。

## 独立测试集结果

当前活动 checkpoint（`resnet50_best.pth`，约 90 MB）在独立测试集上的实测结果：

| 指标 | 结果 |
| --- | --- |
| 测试样本数 | 270 |
| Accuracy | 1.0000 |
| Macro Precision / Recall / F1 | 1.0000 / 1.0000 / 1.0000 |
| 测试集类别分布 | crazing 46、inclusion 44、patches 37、pitted_surface 38、scratches 54、rolled-in_scale 51 |
| CPU 推理耗时 | 约 46.4 秒（batch size 32） |
| 冒烟测试 | `crazing_1.jpg` → `crazing`，置信度 100.0% |
| Web 批量示例 | 六类缺陷各 1 张，6/6 成功 |

> 100% 是指当前 NEU 公开测试划分的结果，不代表真实产线泛化能力。当前分类模型不输出缺陷框，严重程度在缺少 bbox 时会使用整图范围，详见 [`doc/PRD.md`](doc/PRD.md) 的边界说明。

## 界面预览

以下截图均为 `1920×1080` 高清实拍，无字幕浮层和鼠标指针；`09` 为本地 API / Agent Runtime 实测响应，不是独立管理后台 UI。

<table>
  <tr>
    <td width="50%">
      <img src="demo_output/screenshots/01-workbench.png" alt="工作台总览" width="100%">
      <br><sub><b>01 · 工作台总览</b></sub>
    </td>
    <td width="50%">
      <img src="demo_output/screenshots/02-single-upload.png" alt="选择单图试样" width="100%">
      <br><sub><b>02 · 单图上传与参数选择</b></sub>
    </td>
  </tr>
  <tr>
    <td width="50%">
      <img src="demo_output/screenshots/03-single-result.png" alt="单图检测结果" width="100%">
      <br><sub><b>03 · 单图检测结果：类别、置信度、严重度与风险</b></sub>
    </td>
    <td width="50%">
      <img src="demo_output/screenshots/04-evidence-panel.png" alt="检测证据与流程审计" width="100%">
      <br><sub><b>04 · 检测证据与双质量门</b></sub>
    </td>
  </tr>
  <tr>
    <td width="50%">
      <img src="demo_output/screenshots/05-sample-library.png" alt="样本库与图像对比" width="100%">
      <br><sub><b>05 · 样本库与原始/预处理图像对比</b></sub>
    </td>
    <td width="50%">
      <img src="demo_output/screenshots/06-batch-upload.png" alt="批量压缩包上传" width="100%">
      <br><sub><b>06 · 六类缺陷批量压缩包上传</b></sub>
    </td>
  </tr>
  <tr>
    <td width="50%">
      <img src="demo_output/screenshots/07-batch-results.png" alt="批量检测结果" width="100%">
      <br><sub><b>07 · 批量检测结果：6/6 成功</b></sub>
    </td>
    <td width="50%">
      <img src="demo_output/screenshots/08-batch-detail.png" alt="批量单条追溯" width="100%">
      <br><sub><b>08 · 批量单条追溯：原图、预处理图与 JSON</b></sub>
    </td>
  </tr>
  <tr>
    <td colspan="2" width="100%">
      <img src="demo_output/screenshots/09-agent-runtime-api.png" alt="API 与 Agent Runtime 状态" width="100%">
      <br><sub><b>09 · 后端运行证据：/api/health、/api/agent/status 与 /api/agent/tools 实时响应</b></sub>
    </td>
  </tr>
</table>

## 技术栈

- 前端：Vue 3、TypeScript、Vite，组件化单页应用
- 后端：Python、Flask、Gunicorn
- 模型：ResNet-50，支持六类表面缺陷
- Agent：Python Agent Runtime、持久化 Job、MLOps 工具、Codex 动态工具桥
- 飞书：`src/gateway/codex-gateway/`（飞书 WebSocket、Codex App Server、MySQL）
- 部署：Docker 多阶段构建、Docker Compose
- 质量检查：`vue-tsc` 类型检查、GitHub Actions CI
- 推理：CPU 可运行；生产镜像默认安装 CPU 版 PyTorch

支持类别：`crazing`、`inclusion`、`patches`、`pitted_surface`、`scratches`、`rolled-in_scale`。

## Docker 一键部署

### Windows 一键启动

直接双击项目根目录的 `一键启动.cmd`。脚本会自动检查 Docker Desktop、执行构建启动、等待 `/api/health` 通过并打开浏览器。

也可以在 PowerShell 中执行：

```powershell
.\一键启动.cmd
```

如果 PowerShell 执行策略阻止脚本：

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\ops\start-docker.ps1
```

### Linux / macOS

```bash
chmod +x scripts/ops/start-docker.sh
./scripts/ops/start-docker.sh
```

也可以直接执行：

```bash
docker compose up -d --build
```

不使用 Compose 时也可以直接构建和运行：

```bash
docker build -t mfdet-inspection-workbench:latest .
docker run -d \
  --name mfdet-inspection-workbench \
  --restart unless-stopped \
  -p 5000:5000 \
  mfdet-inspection-workbench:latest
```

启动后访问 <http://127.0.0.1:5000>。

- 镜像名：`mfdet-inspection-workbench:latest`
- 容器名：`mfdet-inspection-workbench`
- 健康检查：`GET /api/health`
- 默认端口：`5000`

自定义端口：

```bash
MFDET_PORT=8080 docker compose up -d --build
```

停止服务：

```bash
docker compose down
```

清除运行缓存：

```bash
docker compose down -v
```

首次构建需要访问 npm、PyPI 和 PyTorch 下载源，镜像包含 PyTorch CPU 依赖与模型文件，构建和传输体积较大。

### 网络受限或镜像拉取失败

项目默认从 DaoCloud 公共镜像代理拉取 Node、Python、Go、Debian 和 MySQL 基础镜像，并使用 npmmirror、清华 PyPI 和清华 Debian 源；APT 失败时还会依次回退到 Aliyun 和腾讯镜像。如果这些地址在你的网络中也不可用，可以覆盖为其他可访问的源，不需要修改 Dockerfile：

```powershell
$env:NODE_IMAGE = "docker.m.daocloud.io/library/node:22-alpine"
$env:PYTHON_IMAGE = "docker.m.daocloud.io/library/python:3.11-slim"
$env:CODEX_GO_IMAGE = "docker.m.daocloud.io/library/golang:1.23-alpine"
$env:CODEX_NODE_IMAGE = "docker.m.daocloud.io/library/node:22-alpine"
$env:CODEX_RUNTIME_IMAGE = "docker.m.daocloud.io/library/debian:bookworm-slim"
$env:MYSQL_IMAGE = "docker.m.daocloud.io/library/mysql:8.4"
$env:GO_PROXY = "https://goproxy.cn,https://goproxy.io,direct"
$env:NPM_REGISTRY = "https://registry.npmmirror.com"
$env:PIP_INDEX_URL = "https://pypi.tuna.tsinghua.edu.cn/simple"
$env:TORCH_INDEX_URL = "https://download.pytorch.org/whl/cpu"
$env:TORCH_FIND_LINKS = "https://mirrors.aliyun.com/pytorch-wheels/cpu/"
$env:APT_MIRROR = "http://mirrors.aliyun.com/debian"
$env:APT_SECURITY_MIRROR = "http://mirrors.aliyun.com/debian-security"
docker compose up -d --build
```

项目默认先从 Aliyun 的 PyTorch CPU wheel 镜像安装 `torch==2.6.0+cpu` 和 `torchvision==0.21.0+cpu`，失败后自动回退到 `TORCH_INDEX_URL`。若两个地址都无法访问，请替换为当前网络能够访问的 PyTorch CPU wheel 地址。环境变量也可以在项目根目录的 `.env` 中设置。

### 加速 PyTorch 下载

如果 Docker 内下载 `torch-2.6.0+cpu` 很慢，可以先用主机上的 `curl.exe` 断点续传 wheel，再启动 Docker。

Windows：

```powershell
.\scripts\ops\download-wheels.ps1
.\scripts\ops\start-docker.ps1
```

Linux / macOS：

```bash
chmod +x scripts/ops/download-wheels.sh
./scripts/ops/download-wheels.sh
./scripts/ops/start-docker.sh
```

两个 wheel 下载到 `wheels/` 后，Dockerfile 会优先安装本地文件，不再在容器中下载 178 MB 的 PyTorch wheel。Wheel 文件不会提交到 Git。下载中断后重新运行脚本会继续断点续传。

### 加速重建

构建缓存会持久保存 npm、pip、Go 模块和 APT 包。模型数据与源码分层复制，修改普通代码不会重复复制约 118 MB 的模型和图片。

查看具体慢在哪一步：

```powershell
docker compose --progress plain -f compose.yaml -f src/gateway/codex-gateway/compose.mfdet.yaml --profile codex build
```

只重建发生变化的服务：

```powershell
docker compose build mfdet-inspection-workbench
docker compose -f compose.yaml -f src/gateway/codex-gateway/compose.mfdet.yaml --profile codex build codex-gateway
```

## 目录

```text
.
├─ src/
│  ├─ frontend/                 # Vue 3 + TypeScript + Vite 前端
│  ├─ server/                   # Flask API 与 Gunicorn 入口
│  ├─ tools/
│  │  ├─ agent/                 # Agent Runtime、Job、评估与部署工具
│  │  └─ skills/                # 预处理、分类、严重程度、校准与聚合流水线
│  ├─ model/
│  │  ├─ host_model/
│  │  │  ├─ online/             # Codex 等在线主模型配置与一键配置脚本
│  │  │  └─ local/              # 本地大模型目录（不提交权重）
│  │  └─ min_model/
│  │     ├─ train_resnet.py     # ResNet-50 微调训练
│  │     ├─ evaluate_resnet.py  # 独立测试集评估
│  │     └─ data/               # 权重、manifest、示例原图与标注
│  ├─ gateway/
│  │  ├─ codex-gateway/         # 飞书窗口 + Codex App Server + MySQL
│  │  └─ dingtalk/              # 钉钉机器人接口
│  ├─ tests/                    # Python 单元测试
│  └─ config.py                 # 环境变量配置
├─ demo_output/                 # 1080p 实操视频、9 张截图、封面、主页介绍与演示说明
├─ doc/                         # PRD、技术方案、测试说明、配置指南与排期资料
├─ scripts/
│  ├─ demo/                     # 演示录制与封面渲染
│  ├─ ops/                      # Docker、部署、配置中心与 wheel 下载脚本
│  └─ planning/                 # 排期表生成脚本
├─ wheels/                      # 离线 PyTorch wheel 目录（*.whl 不提交）
├─ Dockerfile
├─ compose.yaml
├─ start_web.py                 # Python 直接启动入口
├─ start_bot.py                 # 钉钉机器人启动入口
├─ requirements.txt
├─ AGENTS.md                    # Codex 工作区指令与 MLOps 闭环约束
├─ requirements-docker.txt
└─ README.md
```

## 本地开发

### 1. 启动 Flask 后端

```bash
python -m venv .venv
```

Windows：

```powershell
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python smoke_test.py
python start_web.py
```

Linux / macOS：

```bash
source .venv/bin/activate
python -m pip install -r requirements.txt
python smoke_test.py
python start_web.py
```

默认后端地址为 `http://127.0.0.1:5000`。

### 2. 启动 Vue 前端开发服务器

```bash
cd src/frontend
npm install
npm run dev
```

开发地址为 `http://127.0.0.1:5173`，Vite 会将 `/api` 代理到 Flask 的 `5000` 端口。

### 3. 构建前端

```bash
cd src/frontend
npm install
npm run typecheck
npm run build
```

`npm run typecheck` 使用 `vue-tsc --noEmit` 检查 Vue Props、模板表达式和 API 类型；`npm run build` 会先执行类型检查，再生成 `src/frontend/dist`。Flask 的 `/` 和 `/assets/*` 会自动托管该目录。

## 主要 API

| 方法 | 路径 | 用途 |
| --- | --- | --- |
| `GET` | `/api/health` | 健康检查 |
| `POST` | `/api/pipeline` | 单张图片检测 |
| `POST` | `/api/pipeline/base64` | Base64 图片检测 |
| `POST` | `/api/pipeline/batch` | 批量图片、文件夹或压缩包检测 |
| `POST` | `/api/pipeline/batch/async` | 提交大批量异步任务 |
| `GET` | `/api/pipeline/task/<task_id>` | 查询批量任务进度和结果 |
| `GET` | `/api/batch/item/<id>/<index>` | 获取批量单项图像 |
| `GET` | `/api/gallery/sample` | 加载样本库 |
| `POST` | `/api/orchestrator` | 可选 LLM 编排器 |
| `GET` | `/api/orchestrator/status` | 编排器状态 |
| `GET` | `/api/agent/status` | Agent Runtime 状态 |
| `GET` | `/api/agent/tools` | Agent 工具目录 |
| `GET` | `/api/agent/jobs` | 最近异步 Job |
| `GET` | `/api/agent/jobs/<job_id>` | Job 进度、结果与日志 |
| `POST` | `/api/agent/invoke` | 直接调用 Agent 工具 |
| `POST` | `/api/agent/codex/tool-call` | Codex Gateway 工具回调 |

## LLM 配置（可选）

推荐双击根目录的 `一键可视化配置.cmd`，或运行图形化配置中心，统一管理 `.env`、Codex `config.toml`、网关 `bot.yaml`、飞书应用登记和 Docker 重启：

```powershell
.\一键可视化配置.cmd
```

界面包含服务端口、主模型/API Key、飞书机器人、MiMo/DashScope、网关运行参数、Docker 镜像源、Agent/MySQL/密钥。飞书 App Secret 只用于登记，不会保存到文件。

修改 Codex 默认模型后，保持“飞书应用模型跟随 Codex 默认模型”勾选并点击“重启全部”，配置中心会自动同步数据库中已登记飞书应用的模型，避免继续使用旧模型名。

复制 `.env.example` 为 `.env` 并填写需要的服务。Compose 会自动读取项目根目录的 `.env`。

```bash
cp .env.example .env
```

不配置 API Key 时自动使用规则引擎，不影响图像检测。Windows 下可运行在线主模型一键配置：

```powershell
.\src\model\host_model\online\configure-llm.cmd -Provider openai
```

详细变量见 [配置指南](doc/CONFIG_GUIDE.md)。不要提交 `.env`。

## Agent MLOps 工具

Agent Runtime 提供以下受控工具：

| 工具 | 用途 |
| --- | --- |
| `mfdet.status` | 查看 Agent、活动模型与工作台状态 |
| `mfdet.models_list` | 查看 checkpoint、评估报告与部署记录 |
| `mfdet.training_start` | 启动异步 ResNet-50 微调，生成候选模型 |
| `mfdet.evaluation_start` | 在独立清单（默认 270 张测试集）上评估 |
| `mfdet.jobs_list` / `mfdet.jobs_get` | 查询异步作业进度、结果和日志 |
| `mfdet.model_activate` | 核验评估报告、备份并热切换现网模型 |
| `mfdet.deployment_verify` | 验证现网模型、前端构建和一次真实推理 |
| `mfdet.deployment_rollback` | 恢复部署备份并重新验证 |
| `mfdet.pipeline_run` | 执行单图完整流水线并返回详细飞书卡片 Markdown |
| `mfdet.pipeline_batch` | 执行压缩包或多图批量检测，返回汇总卡片和完整报告文件 |

命令行调用示例：

```powershell
python -m src.tools.agent.cli status
python -m src.tools.agent.cli invoke mfdet.models_list
python -m src.tools.agent.cli invoke mfdet.evaluation_start '{"checkpoint":"src/model/min_model/data/checkpoints/resnet50_best.pth"}'
```

训练和评估会创建 `.mfdet/agent/jobs/<job_id>.json`、日志和评估报告。模型激活必须提供匹配评估报告并传 `confirm=true`，当前权重会先备份到 `.mfdet/agent/backups/`。

### 飞书图片与压缩包自动检测

- 只上传一张图片、不输入文字也会自动调用 `mfdet.pipeline_run`，回复详细飞书结果卡片。
- 处理中卡片会流式显示附件下载、Codex 规划、流水线执行、文档生成等后台阶段，并显示实时进度条；完成后切换为绿色完成态或红色失败态。
- 卡片包含缺陷类别、原始/校准置信度、全部类别概率、ResNet/CLIP 对比、严重程度、风险等级、面积占比、质量门禁、不确定性标记、处置建议和耗时。
- 结果使用飞书 Card JSON 2.0 表格排版，重点字段和分类概率更易读。
- 只上传 `.zip`、`.tar`、`.tar.gz` 或 `.tgz` 压缩包也会自动调用 `mfdet.pipeline_batch` 逐张识别。
- 压缩包处理完成后会生成完整 Markdown 报告并自动写入飞书文档，结果卡片末尾附带文档链接。
- 飞书附件和单次批量默认限制约 30 MB，压缩包最多处理 200 张支持格式的图片。
- 飞书应用需要具备消息发送和云文档创建权限；文档创建失败时仍会返回完整结果卡片并说明原因。

推荐使用安全引导脚本准备配置并登记飞书 App；App Secret 通过隐藏输入和 stdin 交给 `appctl`，不会写入 YAML、`.env`、命令参数或仓库：

```powershell
.\src\gateway\codex-gateway\scripts\bootstrap-mfdet-feishu.ps1 -AppId <你的飞书AppID>
```

脚本首次运行前要求 `src/gateway/codex-gateway/runtime/home/.codex/auth.json` 已存在。若只是准备本地 `.env` 和 `bot.yaml`，可先运行 `-PrepareOnly`。

1. 创建本地配置：

```powershell
Copy-Item .env.example .env
New-Item -ItemType Directory -Path src\gateway\codex-gateway\runtime\config -Force
Copy-Item src\gateway\codex-gateway\mfdet-bot.yaml.template src\gateway\codex-gateway\runtime\config\bot.yaml
```

`.env` 中的 `CODEX_WORKSPACE_BOT_ATTACHMENT_KEY_V1` 和 `CODEX_WORKSPACE_BOT_ACTION_RESULT_KEY_V1` 必须是各自独立、稳定保存的 base64 编码 32 字节密钥，可分别用 `openssl rand -base64 32` 生成；不要提交真实值。

2. 准备 Codex 登录状态。在正常用户终端执行 `codex login`。引导脚本会自动把 `%USERPROFILE%\.codex\auth.json` 复制到 `src/gateway/codex-gateway/runtime/home/.codex/auth.json`；也可以手动复制该文件。

如果改用 OpenAI API Key 而不是 Codex 登录态：把 Key 写入项目 `.env` 的 `OPENAI_API_KEY`，并把 `src/model/host_model/online/codex-config.openai.template.toml` 复制为 `src/gateway/codex-gateway/runtime/home/.codex/config.toml`。Key 只通过环境变量传入容器，不写进 TOML。

3. 启动带 Codex Gateway 的组合：

```powershell
docker compose -f compose.yaml -f src/gateway/codex-gateway/compose.mfdet.yaml --profile codex up -d --build
```

4. 使用上面的引导脚本登记飞书 App。脚本使用幂等 `upsert`，不会把 App Secret 写入仓库或命令参数；已登记过时也可以安全重跑。

Web 工作区中的 Codex 根目录为 `/workspace/mfdet-pipeline-github`，会加载根目录 `AGENTS.md`。通过飞书可发送例如：

```text
先检查当前模型，启动 3 个 epoch 的候选模型训练；完成后在测试集上评估，把结果发给我，不要自动上线。
```

Codex 会调用 `mfdet.training_start`、`mfdet.jobs_get` 和 `mfdet.evaluation_start`。收到评估结果后，只有用户明确确认，Codex 才能用 `confirm=true` 调用 `mfdet.model_activate`，随后执行 `mfdet.deployment_verify`。

详细桥接契约见 [MFDet Agent Bridge](src/gateway/codex-gateway/docs/08-mfdet-agent-bridge.md)。

## 重新训练

```bash
python -m src.model.min_model.train_resnet
```

训练脚本会覆盖保存 `src/model/min_model/data/checkpoints/resnet50_best.pth`，重新训练前请先备份现有权重。

## 当前边界与验证说明

- 当前模型使用 NEU 钢材表面缺陷公开数据集验证方法链路，不是真实轨道交通轴承磁粉检测产线模型。
- 当前分类模型不输出缺陷框；无 bbox 时严重程度评估默认使用整图范围，因此严重度会倾向 `severe`，后续需接入检测/分割模型或人工框选。
- `mfdet.*` Agent Runtime 与飞书网关代码已集成；本次本地演示验证了 Web 工作台、REST API 与 Agent Runtime，未连接真实飞书租户。
- 前端构建、冒烟测试、270 张独立测试评估、单图与批量 Web 链路均已实测。
- 现有 `pytest` 套件结果为 `11 passed, 1 failed`；失败项为 `test_single_card_contains_detailed_analysis_sections` 的既有文案断言不一致（测试期望“类别概率”，实现输出“分类概率”），不影响当前推理链路。
