# 配置指南

项目不要求配置 LLM 才能运行。没有配置 API Key 时，编排器会自动使用规则引擎；ResNet-50 分类、Web 界面和检测接口均正常工作。

首次测试建议先双击根目录的 `一键启动.cmd`，完整验收步骤见 [快速测试指南](快速测试指南.md)。需要自定义端口或可选模型时，复制 `.env.example` 为 `.env` 后编辑；飞书 / Codex Gateway 属于本地可选组件，不随公开仓库分发。

## 1. 创建本地配置

复制模板：

```bash
cp .env.example .env
```

Windows PowerShell：

```powershell
Copy-Item .env.example .env
```

`.env` 已被 `.gitignore` 忽略，不要提交到 GitHub。

Windows 下也可以使用在线主模型一键配置脚本，Key 同样只写入根目录 `.env`：

```powershell
.\src\model\host_model\online\configure-llm.cmd
```

## 2. LLM 配置（可选）

| 变量 | 说明 |
| --- | --- |
| `LLM_PROVIDER` | `auto`、`mimo` 或 `dashscope` |
| `MIMO_API_KEY` | 小米 MiMo API Key |
| `MIMO_MODEL` | 默认 `mimo-v2-flash` |
| `MIMO_BASE_URL` | 默认 `https://api.mimo-v2.com/v1` |
| `DASHSCOPE_API_KEY` | 阿里云 DashScope API Key |
| `DASHSCOPE_MODEL` | 默认 `qwen-turbo` |

`auto` 模式优先使用 MiMo，其次使用 DashScope。也可以只通过环境变量或启动参数传入，不必写入 `.env`。

使用 MiMo 时只需安装基础依赖；使用 DashScope 时还需要安装可选 SDK：

```bash
python -m pip install dashscope
```

## 3. Web 服务配置

| 变量 | 默认值 | 说明 |
| --- | --- | --- |
| `WEB_PORT` | `5000` | Web 端口 |
| `LOG_LEVEL` | `INFO` | 日志级别 |

默认只监听 `127.0.0.1`，避免在开发机上意外暴露到局域网。需要远程访问时可显式指定：

```bash
python start_web.py --host 0.0.0.0 --port 5000
```

## 4. 钉钉机器人配置（可选）

| 变量 | 说明 |
| --- | --- |
| `DINGTALK_TOKEN` | 钉钉机器人 Token |
| `DINGTALK_SECRET` | 签名密钥，可选 |
| `BOT_PORT` | 机器人端口，默认 `8080` |

启动命令：

```bash
python start_bot.py
```

Webhook 地址为 `http://<服务器地址>:8080/webhook`，健康检查地址为 `/health`。

## 5. 安全建议

- 不要提交 `.env`、Token、API Key 或真实群聊回调地址。
- 如果密钥曾经被发送到公开位置，请立即在服务商控制台撤销并重新生成。
- 公网部署时请使用反向代理、HTTPS 和访问控制，不建议直接暴露 Flask 调试服务。
