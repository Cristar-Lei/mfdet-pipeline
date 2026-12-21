#!/usr/bin/env python3
"""Web界面启动脚本（集成编排器）

使用方式：
    python start_web.py
    python start_web.py --port 5000 --api-key YOUR_KEY

说明：
    在原有Flask Web界面基础上，集成主模型编排器，
    支持pipeline模式（原有）和agent模式（新增）两种检测方式。
"""

import sys
import os
import argparse
import logging

_project_root = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, _project_root)
os.chdir(_project_root)

# 加载配置
from src.config import config


def main():
    parser = argparse.ArgumentParser(description="磁粉检测Web界面")
    parser.add_argument("--host", default="127.0.0.1", help="监听地址")
    parser.add_argument("--port", type=int, default=config.web_port, help="监听端口")
    parser.add_argument("--api-key", default="", help="LLM API Key")
    parser.add_argument("--provider", default="", help="LLM提供商 (auto/mimo/dashscope)")
    parser.add_argument("--log-level", default=config.log_level, help="日志级别")
    parser.add_argument("--debug", action="store_true", help="启用 Flask 调试模式")
    args = parser.parse_args()

    logging.basicConfig(
        level=getattr(logging, args.log_level.upper()),
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )

    # 导入 Flask 应用与编排器路由注册函数
    from src.server.app import app, register_orchestrator_routes

    # 添加编排器API端点
    from src.tools.skills.orchestrator import Orchestrator

    api_key = args.api_key or config.llm_api_key
    provider = args.provider or config.llm_provider
    orch = Orchestrator(
        project_root=_project_root,
        llm_api_key=api_key,
        llm_provider=provider,
    )
    register_orchestrator_routes(orch)

    print("=" * 60)
    print("  磁粉检测 AI 智能分析系统 - Web界面")
    print("=" * 60)
    print(f"  访问地址: http://localhost:{args.port}")
    print(f"  编排器API: http://localhost:{args.port}/api/orchestrator")
    print(f"  LLM提供商: {provider}")
    print(f"  LLM模式: {'智能调度' if api_key else '规则引擎（降级）'}")
    print("=" * 60)

    app.run(
        host=args.host,
        port=args.port,
        debug=args.debug,
        use_reloader=args.debug,
    )


if __name__ == "__main__":
    main()
