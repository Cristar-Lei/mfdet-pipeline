"""Flask integration for the MFDet Agent Runtime and Codex Gateway."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

from flask import jsonify, request

from .runtime import AgentRuntime


_runtimes: dict[str, AgentRuntime] = {}


def get_agent_runtime(project_root: str | Path) -> AgentRuntime:
    key = str(Path(project_root).resolve())
    if key not in _runtimes:
        _runtimes[key] = AgentRuntime(key)
    return _runtimes[key]


def _codex_tool_result(result: dict[str, Any]):
    payload = {
        "success": bool(result.get("success")),
        "contentItems": [
            {
                "type": "inputText",
                "text": json.dumps(result, ensure_ascii=False),
            }
        ],
    }
    return jsonify(payload)


def register_agent_routes(app, project_root: str | Path) -> AgentRuntime:
    if "api_agent_status" in app.view_functions:
        return _runtimes[str(Path(project_root).resolve())]

    runtime = get_agent_runtime(project_root)

    def codex_authorized() -> bool:
        expected = os.environ.get("MFDET_AGENT_TOKEN", "").strip()
        if not expected:
            return True
        supplied = request.headers.get("X-MFDET-Agent-Token", "").strip()
        return supplied == expected

    @app.route("/api/agent/status", methods=["GET"], endpoint="api_agent_status")
    def api_agent_status():
        return jsonify(runtime.invoke("mfdet.status"))

    @app.route("/api/agent/tools", methods=["GET"], endpoint="api_agent_tools")
    def api_agent_tools():
        return jsonify({"tools": list(runtime.supported_tools.values())})

    @app.route("/api/agent/jobs", methods=["GET"], endpoint="api_agent_jobs")
    def api_agent_jobs():
        limit = request.args.get("limit", "50")
        return jsonify(runtime.invoke("mfdet.jobs_list", {"limit": int(limit)}))

    @app.route("/api/agent/jobs/<job_id>", methods=["GET"], endpoint="api_agent_job")
    def api_agent_job(job_id):
        log_lines = request.args.get("log_lines", "40")
        return jsonify(
            runtime.invoke(
                "mfdet.jobs_get",
                {"job_id": job_id, "log_lines": int(log_lines)},
            )
        )

    @app.route("/api/agent/invoke", methods=["POST"], endpoint="api_agent_invoke")
    def api_agent_invoke():
        if not codex_authorized():
            return jsonify({"success": False, "error": "unauthorized"}), 401
        payload = request.get_json(silent=True) or {}
        result = runtime.invoke(
            payload.get("tool", ""),
            payload.get("arguments") if isinstance(payload.get("arguments"), dict) else {},
            {"actor_open_id": payload.get("actor")},
            {},
        )
        return jsonify(result)

    @app.route(
        "/api/agent/codex/tool-call",
        methods=["POST"],
        endpoint="api_agent_codex_tool_call",
    )
    def api_agent_codex_tool_call():
        if not codex_authorized():
            return _codex_tool_result({"success": False, "error": "unauthorized"})
        payload = request.get_json(silent=True) or {}
        route = payload.get("route") if isinstance(payload.get("route"), dict) else {}
        context = payload.get("context") if isinstance(payload.get("context"), dict) else {}
        result = runtime.invoke(
            str(payload.get("tool") or ""),
            payload.get("arguments") if isinstance(payload.get("arguments"), dict) else {},
            route,
            context,
        )
        return _codex_tool_result(result)

    return runtime
