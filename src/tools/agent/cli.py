"""Command-line interface for the MFDet Agent Runtime."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[3]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.tools.agent.runtime import AgentRuntime


def main() -> int:
    parser = argparse.ArgumentParser(description="MFDet Agent Runtime CLI")
    subparsers = parser.add_subparsers(dest="command", required=True)

    subparsers.add_parser("status", help="Show Agent status")
    subparsers.add_parser("tools", help="List Agent tools")

    invoke = subparsers.add_parser("invoke", help="Invoke an Agent tool")
    invoke.add_argument("tool")
    invoke.add_argument("arguments", nargs="?", default="{}")
    invoke.add_argument("--actor", default="cli")

    jobs = subparsers.add_parser("jobs", help="List or get jobs")
    jobs.add_argument("job_id", nargs="?")
    jobs.add_argument("--limit", type=int, default=50)
    jobs.add_argument("--log-lines", type=int, default=40)

    args = parser.parse_args()
    runtime = AgentRuntime(PROJECT_ROOT)

    if args.command == "status":
        result = runtime.invoke("mfdet.status")
    elif args.command == "tools":
        result = {"success": True, "tools": list(runtime.supported_tools.values())}
    elif args.command == "invoke":
        try:
            arguments = json.loads(args.arguments)
        except json.JSONDecodeError as exc:
            parser.error(f"Invalid JSON arguments: {exc}")
        if not isinstance(arguments, dict):
            parser.error("arguments must be a JSON object")
        result = runtime.invoke(args.tool, arguments, {"actor_open_id": args.actor}, {})
    else:
        if args.job_id:
            result = runtime.invoke(
                "mfdet.jobs_get",
                {"job_id": args.job_id, "log_lines": args.log_lines},
            )
        else:
            result = runtime.invoke("mfdet.jobs_list", {"limit": args.limit})

    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result.get("success", True) else 1


if __name__ == "__main__":
    raise SystemExit(main())
