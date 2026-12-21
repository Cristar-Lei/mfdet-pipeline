"""钉钉机器人核心实现

支持的消息类型：
- text: 文本消息
- pictureMedia: 图片消息（从钉钉下载图片后处理）
- richText: 富文本消息（提取图片URL）

钉钉机器人文档：
- 企业内部机器人：https://open.dingtalk.com/document/orgapp/robot-overview
- 消息接收：https://open.dingtalk.com/document/orgapp/receive-message
"""

import hashlib
import hmac
import base64
import time
import json
import logging
import os
import re
import tempfile
import urllib.parse
from typing import Dict, Optional, Any, Callable
from dataclasses import dataclass, field
from pathlib import Path

import requests
from flask import Flask, request, jsonify

logger = logging.getLogger(__name__)


# ═══════════════════════════════════════════════════════════════
# 1. 数据结构
# ═══════════════════════════════════════════════════════════════

@dataclass
class DingTalkMessage:
    """钉钉消息结构"""
    msg_id: str = ""                    # 消息ID
    msg_type: str = ""                  # 消息类型：text/pictureMedia/richText
    content: str = ""                   # 文本内容
    image_urls: list = field(default_factory=list)  # 图片URL列表
    sender_id: str = ""                 # 发送者ID
    sender_nick: str = ""               # 发送者昵称
    chatbot_corp_id: str = ""           # 企业ID
    conversation_id: str = ""           # 会话ID
    conversation_type: str = ""         # 会话类型：1=单聊 2=群聊
    session_webhook: str = ""           # 回复Webhook
    raw: Dict = field(default_factory=dict)  # 原始消息


@dataclass
class DingTalkResponse:
    """钉钉回复消息"""
    msg_type: str = "text"              # text/markdown/actionCard
    content: str = ""                   # 消息内容
    title: str = ""                     # 标题（markdown/actionCard用）


# ═══════════════════════════════════════════════════════════════
# 2. 钉钉API工具类
# ═══════════════════════════════════════════════════════════════

class DingTalkAPI:
    """钉钉API工具类"""

    BASE_URL = "https://oapi.dingtalk.com"

    def __init__(self, token: str, secret: str = ""):
        self.token = token
        self.secret = secret

    def _sign(self, timestamp: str) -> str:
        """生成签名"""
        if not self.secret:
            return ""
        string_to_sign = f"{timestamp}\n{self.secret}"
        hmac_code = hmac.new(
            self.secret.encode("utf-8"),
            string_to_sign.encode("utf-8"),
            digestmod=hashlib.sha256
        ).digest()
        return urllib.parse.quote_plus(base64.b64encode(hmac_code))

    def download_image(self, media_id: str) -> Optional[bytes]:
        """从钉钉下载图片

        Args:
            media_id: 钉钉图片的mediaId

        Returns:
            图片字节数据，失败返回None
        """
        try:
            timestamp = str(round(time.time() * 1000))
            sign = self._sign(timestamp)

            url = f"{self.BASE_URL}/media/get"
            params = {
                "access_token": self.token,
                "mediaId": media_id,
            }
            if sign:
                params["timestamp"] = timestamp
                params["sign"] = sign

            resp = requests.get(url, params=params, timeout=30)
            if resp.status_code == 200 and resp.headers.get("content-type", "").startswith("image/"):
                return resp.content
            else:
                logger.error(f"Download image failed: {resp.status_code} {resp.text[:200]}")
                return None
        except Exception as e:
            logger.error(f"Download image error: {e}")
            return None

    def send_message(self, webhook_url: str, response: DingTalkResponse) -> bool:
        """通过Webhook发送消息

        Args:
            webhook_url: 钉钉Webhook地址
            response: 回复消息

        Returns:
            是否成功
        """
        try:
            if response.msg_type == "markdown":
                payload = {
                    "msgtype": "markdown",
                    "markdown": {
                        "title": response.title,
                        "text": response.content,
                    }
                }
            elif response.msg_type == "actionCard":
                payload = {
                    "msgtype": "actionCard",
                    "actionCard": {
                        "title": response.title,
                        "text": response.content,
                        "btnOrientation": "0",
                    }
                }
            else:
                payload = {
                    "msgtype": "text",
                    "text": {"content": response.content}
                }

            resp = requests.post(webhook_url, json=payload, timeout=10)
            if resp.status_code == 200:
                result = resp.json()
                if result.get("errcode") == 0:
                    return True
                logger.error(f"Send message failed: {result}")
            return False
        except Exception as e:
            logger.error(f"Send message error: {e}")
            return False


# ═══════════════════════════════════════════════════════════════
# 3. 消息解析器
# ═══════════════════════════════════════════════════════════════

class MessageParser:
    """解析钉钉消息"""

    @staticmethod
    def parse(raw_data: Dict) -> DingTalkMessage:
        """解析钉钉回调的原始数据

        Args:
            raw_data: 钉钉POST的JSON数据

        Returns:
            DingTalkMessage 结构化消息
        """
        msg = DingTalkMessage(raw=raw_data)

        # 基础字段
        msg.msg_id = raw_data.get("msgId", "")
        msg.msg_type = raw_data.get("msgtype", "")
        msg.sender_id = raw_data.get("senderStaffId", "") or raw_data.get("senderId", "")
        msg.sender_nick = raw_data.get("senderNick", "")
        msg.chatbot_corp_id = raw_data.get("chatbotCorpId", "")
        msg.conversation_id = raw_data.get("conversationId", "")
        msg.conversation_type = raw_data.get("conversationType", "")
        msg.session_webhook = raw_data.get("sessionWebhook", "")

        # 解析消息内容
        if msg.msg_type == "text":
            text_content = raw_data.get("text", {}).get("content", "")
            msg.content = text_content.strip()

        elif msg.msg_type == "pictureMedia":
            # 图片消息：提取图片URL
            content = raw_data.get("content", {})
            media_id = content.get("mediaId", "")
            if media_id:
                msg.image_urls.append(media_id)
            msg.content = "[图片消息]"

        elif msg.msg_type == "richText":
            # 富文本消息：提取文本和图片
            content = raw_data.get("content", {})
            rich_text = content.get("richText", [])
            for item in rich_text:
                if item.get("type") == "text":
                    msg.content += item.get("text", "")
                elif item.get("type") == "picture":
                    url = item.get("url", "")
                    if url:
                        msg.image_urls.append(url)

        return msg


# ═══════════════════════════════════════════════════════════════
# 4. 钉钉机器人主类
# ═══════════════════════════════════════════════════════════════

class DingTalkBot:
    """钉钉机器人

    使用方式：
        bot = DingTalkBot(token="xxx", secret="yyy")

        # 设置消息处理器
        @bot.on_message
        def handle(msg: DingTalkMessage) -> DingTalkResponse:
            return DingTalkResponse(content="收到")

        # 启动服务
        bot.start(port=8080)
    """

    def __init__(
        self,
        token: str = "",
        secret: str = "",
        orchestrator=None,
        project_root: str = ".",
    ):
        self.token = token or os.environ.get("DINGTALK_TOKEN", "")
        self.secret = secret or os.environ.get("DINGTALK_SECRET", "")
        self.api = DingTalkAPI(self.token, self.secret)
        self.parser = MessageParser()
        self.orchestrator = orchestrator

        self._handlers = []
        self._image_cache_dir = Path(project_root) / ".mfdet" / "cache" / "images"
        self._image_cache_dir.mkdir(parents=True, exist_ok=True)

    def on_message(self, handler: Callable[[DingTalkMessage], DingTalkResponse]):
        """注册消息处理器（装饰器）"""
        self._handlers.append(handler)
        return handler

    def _process_message(self, msg: DingTalkMessage) -> DingTalkResponse:
        """处理消息

        优先级：
        1. 自定义处理器
        2. 内置处理（调用编排器）
        """
        # 尝试自定义处理器
        for handler in self._handlers:
            try:
                response = handler(msg)
                if response:
                    return response
            except Exception as e:
                logger.error(f"Handler error: {e}")

        # 内置处理
        return self._builtin_handler(msg)

    def _builtin_handler(self, msg: DingTalkMessage) -> DingTalkResponse:
        """内置消息处理器：调用编排器处理图像"""

        # 处理文本消息
        if msg.msg_type == "text":
            text = msg.content.lower().strip()
            if text in ("帮助", "help", "?", "？"):
                return DingTalkResponse(
                    msg_type="markdown",
                    title="帮助信息",
                    content=self._help_text(),
                )
            elif text in ("状态", "status"):
                return self._status_response()
            else:
                return DingTalkResponse(
                    content=f"收到您的消息：{msg.content}\n\n请发送图片进行缺陷检测，或输入'帮助'查看功能。"
                )

        # 处理图片消息
        if msg.image_urls:
            return self._process_images(msg)

        return DingTalkResponse(content="暂不支持该消息类型，请发送图片进行检测。")

    def _process_images(self, msg: DingTalkMessage) -> DingTalkResponse:
        """处理图片消息"""
        if not self.orchestrator:
            return DingTalkResponse(content="系统未就绪：编排器未初始化")

        results = []
        for i, image_ref in enumerate(msg.image_urls):
            try:
                # 下载图片
                if image_ref.startswith("http"):
                    # URL类型
                    resp = requests.get(image_ref, timeout=30)
                    image_bytes = resp.content
                else:
                    # mediaId类型
                    image_bytes = self.api.download_image(image_ref)

                if not image_bytes:
                    results.append(f"图片{i+1}: 下载失败")
                    continue

                # 调用编排器
                result = self.orchestrator.process(
                    image_bytes=image_bytes,
                    filename=f"dingtalk_{msg.msg_id}_{i}.jpg",
                    message="",
                    mode="pipeline",
                )

                # 格式化结果
                results.append(self._format_result(result, i+1))

            except Exception as e:
                logger.error(f"Process image {i} error: {e}")
                results.append(f"图片{i+1}: 处理异常 - {str(e)}")

        # 组装回复
        if len(results) == 1:
            return DingTalkResponse(
                msg_type="markdown",
                title="检测报告",
                content=results[0],
            )
        else:
            content = "\n\n---\n\n".join(results)
            return DingTalkResponse(
                msg_type="markdown",
                title=f"批量检测报告（{len(results)}张）",
                content=content,
            )

    def _format_result(self, result: Dict, index: int) -> str:
        """格式化检测结果为Markdown"""
        data = result.get("data", {})
        success = result.get("success", False)

        if not success:
            errors = result.get("errors", [])
            return f"### 图片{index}\n\n❌ 检测失败: {', '.join(errors)}"

        # 提取关键信息
        defect_class = data.get("defect_class", "未知")
        confidence = data.get("calibrated_confidence", data.get("classification_confidence", 0))
        severity = data.get("severity", "未知")
        risk_level = data.get("risk_level", "未知")
        recommendation = data.get("recommendation", "")
        status = data.get("overall_status", "未知")

        # 状态图标
        status_icon = {
            "completed_high_confidence": "✅",
            "completed_medium_confidence": "⚠️",
            "needs_review": "🔍",
        }.get(status, "❓")

        # 严重程度颜色
        severity_color = {
            "minor": "🟢",
            "moderate": "🟡",
            "severe": "🔴",
        }.get(severity, "⚪")

        # 构建Markdown
        md = f"""### 图片{index} 检测报告

{status_icon} **检测状态**: {status}

| 项目 | 结果 |
|------|------|
| 缺陷类型 | {defect_class} |
| 置信度 | {confidence:.1%} |
| 严重程度 | {severity_color} {severity} |
| 风险等级 | {risk_level} |

**处置建议**: {recommendation}

---
*耗时: {data.get("pipeline_time_ms", 0):.0f}ms*"""

        return md

    def _help_text(self) -> str:
        return """## 🔧 磁粉检测AI系统

### 使用方法
1. **发送图片**: 直接发送磁粉检测图片，系统自动分析
2. **批量检测**: 一次发送多张图片
3. **查看状态**: 输入"状态"

### 检测结果说明
- ✅ 高置信度完成
- ⚠️ 中等置信度
- 🔍 需要人工复核

### 严重程度
- 🟢 轻微 (minor)
- 🟡 中等 (moderate)
- 🔴 严重 (severe)

### 支持的缺陷类型
- crazing (裂纹)
- inclusion (夹杂)
- patches (斑块)
- pitted_surface (麻面)
- scratches (划伤)
- rolled-in_scale (氧化皮压入)
"""

    def _status_response(self) -> DingTalkResponse:
        """系统状态响应"""
        if self.orchestrator:
            status = self.orchestrator.get_status()
            skills = ", ".join([s["name"] for s in status.get("registered_skills", [])])
            content = f"""## 系统状态

- **已注册Skill**: {skills}
- **记忆状态**: {'已加载' if status.get('memory_loaded') else '未加载'}
- **会话轮次**: {status.get('session_turns', 0)}
- **LLM可用**: {'是' if status.get('llm_available') else '否（规则引擎模式）'}
"""
        else:
            content = "## 系统状态\n\n⚠️ 编排器未初始化"

        return DingTalkResponse(msg_type="markdown", title="系统状态", content=content)

    def start(self, host: str = "0.0.0.0", port: int = 8080):
        """启动钉钉机器人服务

        Args:
            host: 监听地址
            port: 监听端口
        """
        app = Flask(__name__)

        @app.route("/webhook", methods=["POST"])
        def webhook():
            """钉钉消息回调入口"""
            try:
                raw_data = request.get_json(force=True)
                logger.info(f"Received message: {json.dumps(raw_data, ensure_ascii=False)[:500]}")

                # 解析消息
                msg = self.parser.parse(raw_data)

                # 处理消息
                response = self._process_message(msg)

                # 通过sessionWebhook回复
                if msg.session_webhook:
                    self.api.send_message(msg.session_webhook, response)

                return jsonify({"errcode": 0, "errmsg": "ok"})

            except Exception as e:
                logger.error(f"Webhook error: {e}", exc_info=True)
                return jsonify({"errcode": -1, "errmsg": str(e)})

        @app.route("/health", methods=["GET"])
        def health():
            """健康检查"""
            return jsonify({"status": "ok", "timestamp": time.time()})

        @app.route("/status", methods=["GET"])
        def status():
            """系统状态"""
            if self.orchestrator:
                return jsonify(self.orchestrator.get_status())
            return jsonify({"status": "orchestrator_not_initialized"})

        logger.info(f"Starting DingTalk bot on {host}:{port}")
        logger.info(f"Webhook URL: http://{host}:{port}/webhook")
        app.run(host=host, port=port, debug=False)
