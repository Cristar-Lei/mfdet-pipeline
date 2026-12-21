"""Gunicorn 入口：注册 Flask API 与可选编排器路由。"""

import os
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))
os.chdir(PROJECT_ROOT)

from src.config import config
from src.server.app import app, register_orchestrator_routes
from src.tools.skills.orchestrator import Orchestrator

_orchestrator = Orchestrator(
    project_root=str(PROJECT_ROOT),
    llm_api_key=config.llm_api_key,
    llm_provider=config.llm_provider,
)
register_orchestrator_routes(_orchestrator)

__all__ = ["app"]
