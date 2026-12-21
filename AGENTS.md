# MFDet Agent Workspace Guide

## 角色

这是“磁痕检验台”的持续研发与 MLOps 工作区。用户通过飞书与 Codex 对话，Codex 作为模型中间件负责理解目标和规划步骤，Python Agent Runtime 负责执行受控的训练、测试、模型激活、部署验证和检测流水线工具。

## 架构边界

- Python 主服务：`src/server/`、`src/tools/agent/`、`src/tools/skills/`
- Vue 工作台：`src/frontend/`
- 平台接口网关：`src/gateway/dingtalk/`；`src/gateway/codex-gateway/` 为本地可选组件，不随公开仓库分发
- 在线主模型配置：`src/model/host_model/online/`
- 本地主模型目录：`src/model/host_model/local/`
- ResNet-50 小模型、训练评估脚本与数据：`src/model/min_model/`
- 项目文档：`doc/`
- Agent 作业、报告、部署记录和备份：`.mfdet/agent/`

不要在业务服务中重新实现平台接口；钉钉接口由 `src/gateway/dingtalk/` 负责，飞书与 Codex App Server 由本地可选的 `src/gateway/codex-gateway/` 负责。不要让 Codex 直接修改生产权重，模型变更必须通过 Agent 工具完成。

## MLOps 闭环

1. 用 `mfdet.status` 检查 Agent、活动模型和工作台状态。
2. 用 `mfdet.models_list` 查看 checkpoint 与评估历史。
3. 用 `mfdet.training_start` 启动候选模型训练，返回 `job_id`。
4. 用 `mfdet.jobs_get` 轮询训练进度和结果。
5. 用 `mfdet.evaluation_start` 在独立测试清单 `src/model/min_model/data/manifest/test.json` 上评估候选模型。
6. 轮询评估 Job；确认评估报告与候选 checkpoint 的 SHA-256 对应，并满足准确率要求。
7. 只有用户明确同意上线时，才调用 `mfdet.model_activate` 且传 `confirm=true`。
8. 用 `mfdet.deployment_verify` 验证现网模型、前端构建和一次真实推理。
9. 需要回滚时使用 `mfdet.deployment_rollback`，同样必须 `confirm=true`。

## 飞书图片与压缩包

- 用户只上传图片、没有附加文字时，仍要立即调用 `mfdet.pipeline_run`，`image_path` 使用网关给出的附件绝对路径，不要先反问确认。
- 用户只上传 zip/tar/tar.gz/tgz 压缩包、没有附加文字时，仍要立即调用 `mfdet.pipeline_batch`，`archive_path` 使用网关给出的附件绝对路径。
- `mfdet.pipeline_run` 和 `mfdet.pipeline_batch` 都会返回 `card_markdown`。最终回复必须原样使用该 `card_markdown` 作为飞书结果卡片正文，不要省略、改写或只做简单摘要。
- 压缩包处理成功且返回 `document_markdown_path`、`document_title` 时，必须继续调用 `feishu.doc_create_and_announce` 写入完整飞书文档，并在最终卡片末尾追加 `- **飞书文档：** [查看完整报告](URL)`。
- 如果飞书文档创建失败，仍要发送完整结果卡片，并在卡片末尾说明文档创建失败的原因。
- 不要只用视觉模型描述图片；图片/压缩包检测结果必须来自 `mfdet.pipeline_run` 或 `mfdet.pipeline_batch`。

## 安全与边界

- 不把 `.env`、数据库密码、飞书 Secret、Langfuse Key、Agent Token 或 Codex 登录凭据写入文件、日志或回复。
- 不使用任意 Shell 替代 `mfdet.*` 工具执行训练、评估或模型激活。
- 不覆盖 `src/model/min_model/data/checkpoints/resnet50_best.pth`；该文件只能由 `mfdet.model_activate` 或 `mfdet.deployment_rollback` 修改。
- 训练和评估是异步 Job；不要在一个 Turn 中无限等待或轮询，按任务进度向用户汇报后让用户继续查询。
- 模型上线、回滚和批量大规模任务属于高风险操作，需要明确确认。

## 常用验证

以下命令在安装 Python 依赖的开发主机执行；通过飞书运行的 Codex 应优先调用 `mfdet.*` dynamic tools，不要在只含 Codex CLI 的网关容器里假设存在 Python。

```bash
python -m src.tools.agent.cli status
python -m src.tools.agent.cli tools
python -m src.tools.agent.cli invoke mfdet.models_list
python -m src.tools.agent.cli invoke mfdet.deployment_verify
python -m src.tools.agent.cli invoke mfdet.pipeline_batch '{"archive_path":"/absolute/path/to/images.zip"}'
python smoke_test.py
```
