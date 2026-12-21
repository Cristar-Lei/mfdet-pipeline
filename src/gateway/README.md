# 平台接口网关

所有外部平台接口统一放在本目录：

- `codex-gateway/`：本地可选组件；飞书机器人，用的是开源项目https://github.com/kid0317/codex_workspace_bot
- `dingtalk/`：钉钉机器人的消息接收、编排调用和检测结果推送

新增其他平台（企业微信、Slack、Webhook 等）时，也在此目录下建立独立子目录，不要在业务服务中直接实现平台协议。
