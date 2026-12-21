"""配置加载模块

自动从 .env 文件和环境变量加载配置。
优先级：环境变量 > .env 文件 > 默认值
"""

import os
from pathlib import Path
from typing import Optional


def load_env(env_path: str = ".env"):
    """加载 .env 文件到环境变量

    Args:
        env_path: .env 文件路径（默认项目根目录）
    """
    path = Path(env_path)
    if not path.exists():
        return

    with open(path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            # 跳过注释和空行
            if not line or line.startswith("#"):
                continue
            # 解析 KEY=VALUE
            if "=" in line:
                key, value = line.split("=", 1)
                key = key.strip()
                value = value.strip()
                # 只在环境变量未设置时加载
                if key and key not in os.environ:
                    os.environ[key] = value


class Config:
    """配置类：统一管理所有配置项"""

    def __init__(self, env_file: Optional[str] = None):
        # 自动查找 .env 文件
        if env_file is None:
            # 从当前文件向上查找
            current = Path(__file__).parent.parent
            env_file = current / ".env"
        
        load_env(str(env_file))

    # ── LLM 配置 ──

    @property
    def llm_provider(self) -> str:
        """LLM提供商: auto / mimo / dashscope"""
        return os.environ.get("LLM_PROVIDER", "auto")

    @property
    def mimo_api_key(self) -> str:
        return os.environ.get("MIMO_API_KEY", "")

    @property
    def mimo_model(self) -> str:
        return os.environ.get("MIMO_MODEL", "mimo-v2-flash")

    @property
    def mimo_base_url(self) -> str:
        return os.environ.get("MIMO_BASE_URL", "https://api.mimo-v2.com/v1")

    @property
    def dashscope_api_key(self) -> str:
        return os.environ.get("DASHSCOPE_API_KEY", "")

    @property
    def dashscope_model(self) -> str:
        return os.environ.get("DASHSCOPE_MODEL", "qwen-turbo")

    @property
    def llm_enabled(self) -> bool:
        return bool(self.mimo_api_key or self.dashscope_api_key)

    @property
    def llm_api_key(self) -> str:
        """获取当前激活的API Key（优先MiMo）"""
        return self.mimo_api_key or self.dashscope_api_key

    @property
    def llm_model(self) -> str:
        """获取当前激活的模型名称"""
        if self.mimo_api_key:
            return self.mimo_model
        return self.dashscope_model

    # ── 钉钉配置 ──

    @property
    def dingtalk_token(self) -> str:
        return os.environ.get("DINGTALK_TOKEN", "")

    @property
    def dingtalk_secret(self) -> str:
        return os.environ.get("DINGTALK_SECRET", "")

    @property
    def dingtalk_enabled(self) -> bool:
        return bool(self.dingtalk_token)

    # ── 服务配置 ──

    @property
    def web_port(self) -> int:
        return int(os.environ.get("WEB_PORT", "5000"))

    @property
    def bot_port(self) -> int:
        return int(os.environ.get("BOT_PORT", "8080"))

    @property
    def log_level(self) -> str:
        return os.environ.get("LOG_LEVEL", "INFO")

    # ── 打印配置 ──

    def print_summary(self):
        """打印配置摘要"""
        print("=" * 50)
        print("  系统配置")
        print("=" * 50)
        print(f"  LLM 模式: {'智能调度' if self.llm_enabled else '规则引擎（降级）'}")
        if self.llm_enabled:
            print(f"  LLM 模型: {self.dashscope_model}")
        print(f"  钉钉机器人: {'已配置' if self.dingtalk_enabled else '未配置'}")
        print(f"  Web 端口: {self.web_port}")
        print(f"  Bot 端口: {self.bot_port}")
        print(f"  日志级别: {self.log_level}")
        print("=" * 50)


# 全局配置实例
config = Config()
