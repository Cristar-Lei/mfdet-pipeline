#!/usr/bin/env python3
"""钉钉机器人启动脚本

使用方式：
    # 设置环境变量
    export DINGTALK_TOKEN="your_token"
    export DINGTALK_SECRET="your_secret"
    export DASHSCOPE_API_KEY="your_api_key"  # 可选，用于LLM决策

    # 启动服务
    python start_bot.py

    # 自定义端口
    python start_bot.py --port 8080

    # 跳过LLM（使用规则引擎）
    python start_bot.py --no-llm

环境变量说明：
    DINGTALK_TOKEN:     钉钉机器人Token（必须）
    DINGTALK_SECRET:    钉钉机器人签名密钥（可选）
    DASHSCOPE_API_KEY:  阿里云DashScope API Key（可选，用于LLM智能调度）
"""

import sys
import os
import argparse
import logging

# 将项目根目录加入 sys.path
_project_root = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, _project_root)
os.chdir(_project_root)

# 加载配置
from src.config import config

from src.tools.skills.orchestrator import Orchestrator
from src.gateway.dingtalk import DingTalkBot


def main():
    parser = argparse.ArgumentParser(description="磁粉检测钉钉机器人")
    parser.add_argument("--host", default="0.0.0.0", help="监听地址 (默认: 0.0.0.0)")
    parser.add_argument("--port", type=int, default=config.bot_port, help="监听端口 (默认: 8080)")
    parser.add_argument("--token", default="", help="钉钉机器人Token")
    parser.add_argument("--secret", default="", help="钉钉机器人签名密钥")
    parser.add_argument("--api-key", default="", help="LLM API Key（自动识别提供商）")
    parser.add_argument("--provider", default="", help="LLM提供商 (auto/mimo/dashscope)")
    parser.add_argument("--no-llm", action="store_true", help="跳过LLM，使用规则引擎")
    parser.add_argument("--log-level", default="INFO", help="日志级别 (默认: INFO)")
    args = parser.parse_args()

    # 配置日志
    logging.basicConfig(
        level=getattr(logging, args.log_level.upper()),
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )

    # 初始化编排器
    api_key = args.api_key or config.llm_api_key
    provider = args.provider or config.llm_provider
    if args.no_llm:
        api_key = ""
        provider = "auto"

    orch = Orchestrator(
        project_root=_project_root,
        llm_api_key=api_key,
        llm_provider=provider,
    )

    # 初始化钉钉机器人
    token = args.token or config.dingtalk_token
    secret = args.secret or config.dingtalk_secret

    bot = DingTalkBot(
        token=token,
        secret=secret,
        orchestrator=orch,
        project_root=_project_root,
    )

    # 打印启动信息
    print("=" * 60)
    print("  磁粉检测 AI 智能分析系统 - 钉钉机器人")
    print("=" * 60)
    print(f"  监听地址: {args.host}:{args.port}")
    print(f"  钉钉Token: {'已配置' if token else '未配置'}")
    print(f"  签名密钥: {'已配置' if secret else '未配置'}")
    print(f"  LLM提供商: {provider}")
    print(f"  LLM模式: {'智能调度' if api_key else '规则引擎（降级）'}")
    if api_key and provider == "mimo":
        print(f"  MiMo模型: {config.mimo_model}")
    elif api_key and provider == "dashscope":
        print(f"  Qwen模型: {config.dashscope_model}")
    print(f"  Webhook: http://{args.host}:{args.port}/webhook")
    print(f"  健康检查: http://{args.host}:{args.port}/health")
    print("=" * 60)

    # 启动服务
    bot.start(host=args.host, port=args.port)


if __name__ == "__main__":
    main()
