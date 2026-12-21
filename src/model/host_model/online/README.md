# 在线主模型配置

主模型当前使用 Codex。本目录保存在线模型的一键配置脚本和配置模板：

- `configure-llm.cmd` / `configure-llm.ps1`：配置 OpenAI、MiMo 或 DashScope Key
- `codex-config.openai.template.toml`：OpenAI API Key 模式的 Codex 配置模板

在项目根目录执行：

```powershell
.\src\model\host_model\online\configure-llm.cmd -Provider openai
```

API Key 写入项目根目录 `.env`，不会写入本目录或 Git。

