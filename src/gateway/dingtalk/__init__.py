"""钉钉机器人接入模块

功能：
- 接收钉钉群消息（图片/文本）
- 调用主模型编排器处理图像
- 推送检测报告到钉钉群

配置：
- DINGTALK_TOKEN: 钉钉机器人Token
- DINGTALK_SECRET: 钉钉机器人签名密钥（可选）
- DINGTALK_WEBHOOK_URL: 钉钉Webhook回调地址

使用方式：
    from src.gateway.dingtalk import DingTalkBot
    bot = DingTalkBot(token="xxx", secret="yyy")
    bot.start(port=8080)
"""

from .bot import DingTalkBot, DingTalkMessage, DingTalkResponse

__all__ = ["DingTalkBot", "DingTalkMessage", "DingTalkResponse"]
