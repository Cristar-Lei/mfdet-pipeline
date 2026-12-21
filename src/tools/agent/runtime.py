"""Tool registry and execution runtime for the MFDet Agent."""

from __future__ import annotations

import base64
import hashlib
import json
import os
import shutil
import subprocess
import sys
import time
import uuid
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from src.paths import (
    CHECKPOINTS_REL,
    CODEX_GATEWAY_REL,
    FRONTEND_DIST_REL,
    MANIFEST_REL,
    ORIGIN_REL,
)

from .models import JobStatus, utc_now
from .reporting import (
    build_batch_card,
    build_batch_document,
    build_single_card,
    compact_pipeline_result,
    extract_images_from_archive,
    is_archive_path,
)
from .store import AgentStore


TOOL_SPECS = [
    {
        "name": "mfdet.status",
        "description": "Show Agent runtime status, active model, jobs, and available MLOps capabilities.",
        "input_schema": {"type": "object", "additionalProperties": False, "properties": {}},
    },
    {
        "name": "mfdet.models_list",
        "description": "List available ResNet checkpoints and evaluation reports.",
        "input_schema": {"type": "object", "additionalProperties": False, "properties": {}},
    },
    {
        "name": "mfdet.jobs_list",
        "description": "List recent Agent jobs and their states.",
        "input_schema": {
            "type": "object",
            "additionalProperties": False,
            "properties": {"limit": {"type": "integer", "minimum": 1, "maximum": 100}},
        },
    },
    {
        "name": "mfdet.jobs_get",
        "description": "Get one Agent job, including progress, result, error, and optional log tail.",
        "input_schema": {
            "type": "object",
            "additionalProperties": False,
            "required": ["job_id"],
            "properties": {
                "job_id": {"type": "string", "minLength": 1},
                "log_lines": {"type": "integer", "minimum": 0, "maximum": 200},
            },
        },
    },
    {
        "name": "mfdet.training_start",
        "description": "Start asynchronous ResNet-50 fine-tuning and produce a candidate checkpoint without overwriting the active model.",
        "input_schema": {
            "type": "object",
            "additionalProperties": False,
            "properties": {
                "epochs": {"type": "integer", "minimum": 1, "maximum": 100},
                "batch_size": {"type": "integer", "minimum": 1, "maximum": 64},
                "learning_rate": {"type": "number", "minimum": 0.000001, "maximum": 0.1},
                "pretrained": {"type": "boolean"},
                "seed": {"type": "integer", "minimum": 1},
            },
        },
    },
    {
        "name": "mfdet.evaluation_start",
        "description": "Start asynchronous evaluation on an independent manifest such as the 270-image test set.",
        "input_schema": {
            "type": "object",
            "additionalProperties": False,
            "required": ["checkpoint"],
            "properties": {
                "checkpoint": {"type": "string", "minLength": 1},
                "manifest": {"type": "string", "minLength": 1},
                "batch_size": {"type": "integer", "minimum": 1, "maximum": 64},
            },
        },
    },
    {
        "name": "mfdet.deployment_verify",
        "description": "Verify the active checkpoint, frontend build, and one real inference call.",
        "input_schema": {"type": "object", "additionalProperties": False, "properties": {}},
    },
    {
        "name": "mfdet.model_activate",
        "description": "Activate a candidate checkpoint after a passing evaluation report and explicit confirmation; creates a backup and hot-reloads the classifier.",
        "input_schema": {
            "type": "object",
            "additionalProperties": False,
            "required": ["checkpoint", "confirm"],
            "properties": {
                "checkpoint": {"type": "string", "minLength": 1},
                "report": {"type": "string"},
                "confirm": {"type": "boolean"},
                "min_accuracy": {"type": "number", "minimum": 0, "maximum": 1},
            },
        },
    },
    {
        "name": "mfdet.deployment_rollback",
        "description": "Restore a deployment backup after explicit confirmation and verify the restored model.",
        "input_schema": {
            "type": "object",
            "additionalProperties": False,
            "required": ["backup", "confirm"],
            "properties": {
                "backup": {"type": "string", "minLength": 1},
                "confirm": {"type": "boolean"},
            },
        },
    },
    {
        "name": "mfdet.pipeline_run",
        "description": "Run the complete detection pipeline on one local image path or base64 image. Returns detailed structured results plus a Feishu-ready card_markdown; reply with card_markdown as the final answer.",
        "input_schema": {
            "type": "object",
            "additionalProperties": False,
            "properties": {
                "image_path": {"type": "string"},
                "image_base64": {"type": "string"},
                "filename": {"type": "string"},
                "method": {"enum": ["resnet", "clip", "both"]},
                "include_images": {"type": "boolean"},
            },
        },
    },
    {
        "name": "mfdet.pipeline_batch",
        "description": "Run the complete detection pipeline on every supported image in one local zip/tar/tar.gz/tgz archive or an image_paths list. Returns compact per-image results and a detailed Feishu-ready card_markdown; reply with card_markdown as the final answer.",
        "input_schema": {
            "type": "object",
            "additionalProperties": False,
            "properties": {
                "archive_path": {"type": "string", "minLength": 1},
                "image_paths": {
                    "type": "array",
                    "minItems": 1,
                    "maxItems": 200,
                    "items": {"type": "string", "minLength": 1},
                },
                "method": {"enum": ["resnet", "clip", "both"]},
                "max_images": {"type": "integer", "minimum": 1, "maximum": 200},
            },
            "oneOf": [
                {"required": ["archive_path"]},
                {"required": ["image_paths"]},
            ],
        },
    },
]


TOOL_ALIASES = {
    "status": "mfdet.status",
    "models_list": "mfdet.models_list",
    "jobs_list": "mfdet.jobs_list",
    "jobs_get": "mfdet.jobs_get",
    "training_start": "mfdet.training_start",
    "evaluation_start": "mfdet.evaluation_start",
    "deployment_verify": "mfdet.deployment_verify",
    "model_activate": "mfdet.model_activate",
    "deployment_rollback": "mfdet.deployment_rollback",
    "pipeline_run": "mfdet.pipeline_run",
    "pipeline_batch": "mfdet.pipeline_batch",
}


class AgentRuntime:
    def __init__(self, project_root: str | Path):
        self.project_root = Path(project_root).resolve()
        self.store = AgentStore(self.project_root)
        self.checkpoints_dir = self.project_root / CHECKPOINTS_REL
        self.manifests_dir = self.project_root / MANIFEST_REL
        self.active_checkpoint = self.checkpoints_dir / "resnet50_best.pth"
        self.supported_tools = {spec["name"]: spec for spec in TOOL_SPECS}

    def canonical_tool(self, tool: str) -> str:
        normalized = str(tool or "").strip()
        if normalized in TOOL_ALIASES:
            return TOOL_ALIASES[normalized]
        if not normalized.startswith("mfdet.") and f"mfdet.{normalized}" in self.supported_tools:
            return f"mfdet.{normalized}"
        return normalized

    def invoke(
        self,
        tool: str,
        arguments: dict[str, Any] | None = None,
        route: dict[str, Any] | None = None,
        context: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        canonical = self.canonical_tool(tool)
        args = arguments if isinstance(arguments, dict) else {}
        if canonical not in self.supported_tools:
            return self._failure(canonical, f"Unsupported tool: {tool}")
        try:
            schema = self.supported_tools[canonical].get("input_schema", {})
            allowed_arguments = set(schema.get("properties", {}).keys())
            unexpected = sorted(set(args.keys()) - allowed_arguments)
            if unexpected:
                raise ValueError(f"Unexpected arguments for {canonical}: {', '.join(unexpected)}")
            handlers = {
                "mfdet.status": self._status,
                "mfdet.models_list": self._models_list,
                "mfdet.jobs_list": self._jobs_list,
                "mfdet.jobs_get": self._jobs_get,
                "mfdet.training_start": self._training_start,
                "mfdet.evaluation_start": self._evaluation_start,
                "mfdet.deployment_verify": self._deployment_verify,
                "mfdet.model_activate": self._model_activate,
                "mfdet.deployment_rollback": self._deployment_rollback,
                "mfdet.pipeline_run": self._pipeline_run,
                "mfdet.pipeline_batch": self._pipeline_batch,
            }
            data = handlers[canonical](args, route or {}, context or {})
            return {"success": True, "tool": canonical, "data": data}
        except Exception as exc:
            return self._failure(canonical, str(exc))

    @staticmethod
    def _failure(tool: str, message: str) -> dict[str, Any]:
        return {
            "success": False,
            "tool": tool,
            "error": message,
            "contentItems": [{"type": "inputText", "text": json.dumps({"success": False, "error": message}, ensure_ascii=False)}],
        }

    def _status(self, _args: dict[str, Any], _route: dict[str, Any], _context: dict[str, Any]) -> dict[str, Any]:
        return {
            "runtime": "mfdet-agent",
            "version": 1,
            "project_root": str(self.project_root),
            "active_checkpoint": self._file_summary(self.active_checkpoint),
            "frontend_built": (self.project_root / FRONTEND_DIST_REL / "index.html").is_file(),
            "codex_gateway_present": (self.project_root / CODEX_GATEWAY_REL / "cmd" / "server").is_dir(),
            "job_counts": self.store.job_summary(),
            "tools": list(self.supported_tools),
        }

    def _models_list(self, _args: dict[str, Any], _route: dict[str, Any], _context: dict[str, Any]) -> dict[str, Any]:
        checkpoints = []
        if self.checkpoints_dir.is_dir():
            for path in sorted(self.checkpoints_dir.glob("*.pth"), key=lambda item: item.stat().st_mtime, reverse=True):
                checkpoint = self._file_summary(path)
                checkpoint["active"] = path.resolve() == self.active_checkpoint.resolve()
                checkpoints.append(checkpoint)

        evaluation_reports = []
        for report in self.store.list_reports():
            if "accuracy" in report and "checkpoint" in report:
                evaluation_reports.append({
                    "path": report["path"],
                    "checkpoint": report["checkpoint"],
                    "checkpoint_sha256": report.get("checkpoint_sha256"),
                    "accuracy": report.get("accuracy"),
                    "macro_f1": report.get("macro_f1"),
                    "sample_count": report.get("sample_count"),
                    "created_at": report.get("created_at"),
                })
        return {
            "active_checkpoint": self._file_summary(self.active_checkpoint),
            "checkpoints": checkpoints,
            "evaluation_reports": evaluation_reports,
            "deployments": self.store.list_deployments(),
        }

    def _jobs_list(self, args: dict[str, Any], _route: dict[str, Any], _context: dict[str, Any]) -> dict[str, Any]:
        limit = self._bounded_int(args.get("limit"), 50, 1, 100)
        return {"jobs": [job.to_dict() for job in self.store.list_jobs(limit)]}

    def _jobs_get(self, args: dict[str, Any], _route: dict[str, Any], _context: dict[str, Any]) -> dict[str, Any]:
        job_id = self._job_id(args.get("job_id"))
        job = self.store.get_job(job_id)
        if job is None:
            raise FileNotFoundError(f"Job not found: {job_id}")
        payload = job.to_dict()
        log_lines = self._bounded_int(args.get("log_lines"), 40, 0, 200)
        if log_lines > 0:
            payload["log_tail"] = self._tail(self.store.log_file(job_id), log_lines)
        return payload

    def _training_start(
        self,
        args: dict[str, Any],
        route: dict[str, Any],
        context: dict[str, Any],
    ) -> dict[str, Any]:
        sanitized = {
            "epochs": self._bounded_int(args.get("epochs"), 10, 1, 100),
            "batch_size": self._bounded_int(args.get("batch_size"), 16, 1, 64),
            "learning_rate": self._bounded_float(args.get("learning_rate"), 1e-3, 1e-6, 0.1),
            "pretrained": self._bounded_bool(args.get("pretrained"), False),
            "seed": self._bounded_int(args.get("seed"), 42, 1, 2_147_483_647),
        }
        job = self.store.create_job("mfdet.training_start", sanitized, route.get("actor_open_id"), context)
        try:
            self._spawn_worker(job.id)
        except Exception as exc:
            self.store.update_job(
                job.id,
                status=JobStatus.FAILED.value,
                completed_at=utc_now(),
                error=f"Failed to start worker: {exc}",
            )
            raise
        return {
            "job_id": job.id,
            "status": JobStatus.QUEUED.value,
            "expected_checkpoint": (CHECKPOINTS_REL / f"agent-{job.id}.pth").as_posix(),
            "arguments": sanitized,
        }

    def _evaluation_start(
        self,
        args: dict[str, Any],
        route: dict[str, Any],
        context: dict[str, Any],
    ) -> dict[str, Any]:
        checkpoint = self._resolve_under(args.get("checkpoint"), self.checkpoints_dir, "checkpoint", must_exist=True)
        manifest_value = args.get("manifest") or (MANIFEST_REL / "test.json").as_posix()
        manifest = self._resolve_under(manifest_value, self.manifests_dir, "manifest", must_exist=True)
        sanitized = {
            "checkpoint": str(checkpoint.relative_to(self.project_root)),
            "manifest": str(manifest.relative_to(self.project_root)),
            "batch_size": self._bounded_int(args.get("batch_size"), 32, 1, 64),
        }
        job = self.store.create_job("mfdet.evaluation_start", sanitized, route.get("actor_open_id"), context)
        try:
            self._spawn_worker(job.id)
        except Exception as exc:
            self.store.update_job(
                job.id,
                status=JobStatus.FAILED.value,
                completed_at=utc_now(),
                error=f"Failed to start worker: {exc}",
            )
            raise
        return {
            "job_id": job.id,
            "status": JobStatus.QUEUED.value,
            "expected_report": str(self.store.reports_dir / f"{job.id}-evaluation.json"),
            "arguments": sanitized,
        }

    def _deployment_verify(
        self,
        _args: dict[str, Any],
        _route: dict[str, Any],
        _context: dict[str, Any],
    ) -> dict[str, Any]:
        return self._verify_active_model()

    def _model_activate(
        self,
        args: dict[str, Any],
        _route: dict[str, Any],
        _context: dict[str, Any],
    ) -> dict[str, Any]:
        if args.get("confirm") is not True:
            raise ValueError("Model activation requires confirm=true")
        candidate = self._resolve_under(args.get("checkpoint"), self.checkpoints_dir, "checkpoint", must_exist=True)
        if candidate.resolve() == self.active_checkpoint.resolve():
            return {"status": "already_active", "checkpoint": str(candidate), "verification": self._verify_active_model()}

        minimum_accuracy = self._bounded_float(args.get("min_accuracy"), 0.99, 0.0, 1.0)
        report = self._load_evaluation_report(candidate, args.get("report"))
        accuracy = float(report.get("accuracy", 0.0))
        if accuracy < minimum_accuracy:
            raise ValueError(
                f"Evaluation accuracy {accuracy:.4f} is below required {minimum_accuracy:.4f}"
            )

        candidate_hash = self._sha256(candidate)
        if report.get("checkpoint_sha256") != candidate_hash:
            raise ValueError("Evaluation report does not match the candidate checkpoint SHA-256")

        timestamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        backup = self.store.backups_dir / f"resnet50_best-{timestamp}.pth"
        had_active = self.active_checkpoint.is_file()
        if had_active:
            shutil.copy2(self.active_checkpoint, backup)

        temporary = self.active_checkpoint.with_suffix(".pth.tmp")
        shutil.copy2(candidate, temporary)
        os.replace(temporary, self.active_checkpoint)
        self._reset_classifier_cache()

        try:
            verification = self._verify_active_model()
        except Exception:
            if had_active:
                shutil.copy2(backup, self.active_checkpoint)
                self._reset_classifier_cache()
            raise

        record = {
            "id": f"deployment-{timestamp}",
            "created_at": utc_now(),
            "status": "active",
            "previous_checkpoint": self._file_summary(backup) if had_active else None,
            "active_checkpoint": self._file_summary(self.active_checkpoint),
            "candidate": self._file_summary(candidate),
            "evaluation": {
                "report": report.get("report_path") or report.get("path"),
                "accuracy": accuracy,
                "macro_f1": report.get("macro_f1"),
                "sample_count": report.get("sample_count"),
            },
            "verification": verification,
        }
        record["record_file"] = str(self.store.save_deployment(record))
        return record

    def _deployment_rollback(
        self,
        args: dict[str, Any],
        _route: dict[str, Any],
        _context: dict[str, Any],
    ) -> dict[str, Any]:
        if args.get("confirm") is not True:
            raise ValueError("Deployment rollback requires confirm=true")
        backup = self._resolve_under(args.get("backup"), self.store.backups_dir, "backup", must_exist=True)
        timestamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        safety = self.store.backups_dir / f"pre-rollback-{timestamp}.pth"
        if self.active_checkpoint.is_file():
            shutil.copy2(self.active_checkpoint, safety)
        temporary = self.active_checkpoint.with_suffix(".pth.tmp")
        shutil.copy2(backup, temporary)
        os.replace(temporary, self.active_checkpoint)
        self._reset_classifier_cache()
        verification = self._verify_active_model()
        record = {
            "id": f"rollback-{timestamp}",
            "created_at": utc_now(),
            "status": "rolled_back",
            "restored_backup": self._file_summary(backup),
            "previous_active_backup": self._file_summary(safety),
            "verification": verification,
        }
        record["record_file"] = str(self.store.save_deployment(record))
        return record

    def _pipeline_run(
        self,
        args: dict[str, Any],
        _route: dict[str, Any],
        _context: dict[str, Any],
    ) -> dict[str, Any]:
        method = str(args.get("method") or "resnet")
        if method not in {"resnet", "clip", "both"}:
            raise ValueError("method must be resnet, clip, or both")

        if args.get("image_path"):
            image_path = self._resolve_media_path(args["image_path"])
            if is_archive_path(image_path):
                return self._run_batch(
                    archive_path=image_path,
                    image_paths=[],
                    method=method,
                    max_images=200,
                )
            image_bytes = image_path.read_bytes()
            filename = str(args.get("filename") or image_path.name)
        elif args.get("image_base64"):
            encoded = str(args["image_base64"])
            if encoded.startswith("data:") and "," in encoded:
                encoded = encoded.split(",", 1)[1]
            image_bytes = base64.b64decode(encoded, validate=True)
            filename = str(args.get("filename") or "agent_image.jpg")
        else:
            raise ValueError("image_path or image_base64 is required")

        if len(image_bytes) > 20 * 1024 * 1024:
            raise ValueError("Image exceeds 20 MB Agent tool limit")

        from src.tools.skills.pipeline import run_pipeline

        result = run_pipeline(
            image_bytes=image_bytes,
            filename=filename,
            source="agent_tool",
            classify_method=method,
        )
        if not args.get("include_images", False):
            result.pop("original_image_base64", None)
            result.pop("processed_image_base64", None)
        result["card_markdown"] = build_single_card(result)
        return result

    def _pipeline_batch(
        self,
        args: dict[str, Any],
        _route: dict[str, Any],
        _context: dict[str, Any],
    ) -> dict[str, Any]:
        method = str(args.get("method") or "resnet")
        if method not in {"resnet", "clip", "both"}:
            raise ValueError("method must be resnet, clip, or both")
        max_images = self._bounded_int(args.get("max_images"), 200, 1, 200)

        has_archive = bool(args.get("archive_path"))
        has_images = args.get("image_paths") is not None
        if has_archive == has_images:
            raise ValueError("Provide exactly one of archive_path or image_paths")

        archive_paths: list[Path] = []
        image_paths: list[Path] = []
        if has_archive:
            archive_paths.append(self._resolve_media_path(args["archive_path"]))
        if has_images:
            raw_paths = args["image_paths"]
            if not isinstance(raw_paths, list) or not raw_paths:
                raise ValueError("image_paths must be a non-empty array")
            if len(raw_paths) > max_images:
                raise ValueError(f"image_paths exceeds max_images={max_images}")
            for raw_path in raw_paths:
                resolved = self._resolve_media_path(raw_path)
                if is_archive_path(resolved):
                    archive_paths.append(resolved)
                else:
                    image_paths.append(resolved)
        if not archive_paths and not image_paths:
            raise ValueError("archive_path or image_paths is required")
        return self._run_batch(
            archive_paths=archive_paths,
            image_paths=image_paths,
            method=method,
            max_images=max_images,
        )

    def _run_batch(
        self,
        method: str,
        max_images: int,
        archive_paths: list[Path] | None = None,
        image_paths: list[Path] | None = None,
        archive_path: Path | None = None,
    ) -> dict[str, Any]:
        archive_list = list(archive_paths or [])
        if archive_path is not None:
            archive_list.insert(0, archive_path)
        image_list = list(image_paths or [])
        entries: list[tuple[str, bytes]] = []
        skipped_count = 0
        source_names: list[str] = []

        for path in archive_list:
            if not is_archive_path(path):
                raise ValueError(f"Unsupported archive format: {path.name}")
            remaining = max_images - len(entries)
            if remaining <= 0:
                skipped_count += 1
                continue
            extracted, skipped = extract_images_from_archive(path, max_images=remaining)
            skipped_count += skipped
            source_names.append(path.name)
            for name, data in extracted:
                entries.append((f"{path.name}/{name}", data))

        for path in image_list:
            if len(entries) >= max_images:
                skipped_count += 1
                continue
            entries.append((path.name, path.read_bytes()))

        if not entries:
            raise ValueError("No supported images were found")

        from src.tools.skills.pipeline import run_pipeline

        started = time.perf_counter()

        def analyze(item: tuple[str, bytes]) -> dict[str, Any]:
            filename, image_bytes = item
            result = run_pipeline(
                image_bytes=image_bytes,
                filename=filename,
                source="agent_batch",
                classify_method=method,
            )
            return compact_pipeline_result(result)

        results: list[dict[str, Any] | None] = [None] * len(entries)
        errors: list[dict[str, Any]] = []
        workers = min(4, len(entries))
        with ThreadPoolExecutor(max_workers=workers) as executor:
            futures = {
                executor.submit(analyze, entry): index
                for index, entry in enumerate(entries)
            }
            for future in as_completed(futures):
                index = futures[future]
                filename = entries[index][0]
                try:
                    results[index] = future.result()
                except Exception as exc:
                    errors.append({"filename": filename, "error": str(exc)})

        completed = [item for item in results if isinstance(item, dict)]
        duration_ms = round((time.perf_counter() - started) * 1000, 2)
        batch_name = ", ".join(source_names) if source_names else f"多图上传（{len(completed)} 张）"
        card_markdown = build_batch_card(
            archive_name=batch_name,
            results=completed,
            errors=errors,
            skipped_count=skipped_count,
            method=method,
            duration_ms=duration_ms,
        )
        document_markdown_path = ""
        document_title = ""
        if archive_list:
            generated_at = datetime.now(timezone.utc).isoformat()
            document_markdown = build_batch_document(
                archive_name=batch_name,
                results=completed,
                errors=errors,
                skipped_count=skipped_count,
                method=method,
                duration_ms=duration_ms,
                generated_at=generated_at,
            )
            document_markdown_path, document_title = self._write_batch_document(
                batch_name,
                document_markdown,
            )
        return {
            "source": "archive" if archive_list else "image_paths",
            "batch_name": batch_name,
            "method": method,
            "total": len(entries),
            "success_count": len(completed),
            "failed_count": len(errors),
            "skipped_count": skipped_count,
            "duration_ms": duration_ms,
            "results": completed,
            "errors": errors,
            "summary": {
                "total": len(entries),
                "success": len(completed),
                "failed": len(errors),
                "skipped": skipped_count,
            },
            "card_markdown": card_markdown,
            "document_markdown_path": document_markdown_path,
            "document_title": document_title,
        }

    def _write_batch_document(self, batch_name: str, markdown: str) -> tuple[str, str]:
        attachment_prefix = os.environ.get("MFDET_CODEX_ATTACHMENT_PREFIX", "").rstrip("/")
        configured_root = os.environ.get("MFDET_CODEX_ATTACHMENT_ROOT", "").strip()
        if configured_root:
            attachment_root = Path(configured_root)
            attachment_prefix = attachment_prefix or "/space/attachments"
        else:
            attachment_root = self.project_root / CODEX_GATEWAY_REL / "runtime" / "attachments"
        reports_dir = attachment_root / "reports"
        reports_dir.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        filename = f"mfdet-batch-{stamp}-{uuid.uuid4().hex[:8]}.md"
        target = reports_dir / filename
        target.write_text(markdown, encoding="utf-8")
        gateway_path = (
            f"{attachment_prefix}/reports/{filename}"
            if attachment_prefix
            else str(target)
        )
        clean_name = " ".join(str(batch_name or "压缩包").split())[:140]
        title = f"磁痕检测批量分析报告 - {clean_name}"
        return gateway_path, title

    def _verify_active_model(self) -> dict[str, Any]:
        if not self.active_checkpoint.is_file():
            raise FileNotFoundError(f"Active checkpoint is missing: {self.active_checkpoint}")
        sample = self.project_root / ORIGIN_REL / "crazing_1.jpg"
        if not sample.is_file():
            raise FileNotFoundError(f"Verification sample is missing: {sample}")

        from src.tools.skills.pipeline import run_pipeline

        result = run_pipeline(
            image_bytes=sample.read_bytes(),
            filename=sample.name,
            source="deployment_verify",
            classify_method="resnet",
        )
        skill2 = result.get("steps", {}).get("skill2_classify", {})
        resnet = skill2.get("resnet", skill2)
        if not isinstance(resnet, dict) or resnet.get("error") or not resnet.get("predicted_class"):
            raise RuntimeError(f"Active model verification failed: {resnet}")
        return {
            "status": "passed",
            "active_checkpoint": self._file_summary(self.active_checkpoint),
            "frontend_built": (self.project_root / FRONTEND_DIST_REL / "index.html").is_file(),
            "sample": sample.name,
            "predicted_class": resnet.get("predicted_class"),
            "confidence": resnet.get("confidence"),
            "overall_status": result.get("overall_status"),
        }

    def _load_evaluation_report(self, checkpoint: Path, requested: Any) -> dict[str, Any]:
        if requested:
            report_path = Path(str(requested))
            if not report_path.is_absolute():
                report_path = self.project_root / report_path
            report_path = report_path.resolve()
            allowed_roots = [self.store.reports_dir.resolve(), (self.project_root / ".mfdet").resolve()]
            if not any(report_path.is_relative_to(root) for root in allowed_roots):
                raise ValueError("Evaluation report must be inside .mfdet")
            if not report_path.is_file():
                raise FileNotFoundError(f"Evaluation report not found: {report_path}")
            with report_path.open("r", encoding="utf-8") as stream:
                report = json.load(stream)
            report["report_path"] = str(report_path)
            return report

        checkpoint_hash = self._sha256(checkpoint)
        for report in self.store.list_reports():
            if report.get("checkpoint_sha256") == checkpoint_hash and "accuracy" in report:
                return report
        raise ValueError("No matching passing evaluation report was found for this checkpoint")

    def _reset_classifier_cache(self) -> None:
        from src.tools.skills.skill2_classify import reset_model_cache

        reset_model_cache()

    def _spawn_worker(self, job_id: str) -> None:
        log_path = self.store.log_file(job_id)
        log_path.parent.mkdir(parents=True, exist_ok=True)
        allowed_prefixes = ("CUDA_", "NVIDIA_", "OMP_", "MKL_", "OPENBLAS_", "TORCH_")
        allowed_names = {
            "PATH", "HOME", "LANG", "LC_ALL", "TMPDIR", "TEMP", "TMP",
            "USERPROFILE", "APPDATA", "LOCALAPPDATA", "SystemRoot", "WINDIR",
        }
        env = {
            key: value
            for key, value in os.environ.items()
            if key in allowed_names or key.startswith(allowed_prefixes)
        }
        env["MFDET_AGENT_STATE_DIR"] = str(self.store.root)
        env["MFDET_PROJECT_ROOT"] = str(self.project_root)
        with log_path.open("a", encoding="utf-8") as log_stream:
            popen_options = {
                "cwd": str(self.project_root),
                "env": env,
                "stdout": log_stream,
                "stderr": subprocess.STDOUT,
            }
            if os.name != "nt":
                popen_options["start_new_session"] = True
            process = subprocess.Popen(
                [sys.executable, "-m", "src.tools.agent.worker", "--job-id", job_id],
                **popen_options,
            )
        self.store.update_job(job_id, pid=process.pid)

    def _resolve_media_path(self, value: Any) -> Path:
        value_text = str(value)
        attachment_prefix = os.environ.get("MFDET_CODEX_ATTACHMENT_PREFIX", "/space/attachments").rstrip("/")
        attachment_root = os.environ.get(
            "MFDET_CODEX_ATTACHMENT_ROOT",
            str(self.project_root / CODEX_GATEWAY_REL / "runtime" / "attachments"),
        )
        if attachment_prefix and value_text.startswith(attachment_prefix + "/"):
            relative = value_text[len(attachment_prefix) + 1:]
            value = Path(attachment_root) / relative

        roots = [
            self.project_root / ORIGIN_REL,
            self.project_root / ".mfdet" / "agent" / "media",
            self.project_root / CODEX_GATEWAY_REL / ".codex-workspace-bot" / "attachments",
            self.project_root / CODEX_GATEWAY_REL / "runtime" / "attachments",
            Path(attachment_root),
        ]
        extra = os.environ.get("MFDET_AGENT_MEDIA_ROOTS", "")
        for item in extra.split(os.pathsep):
            if item.strip():
                roots.append(Path(item.strip()).resolve())
        return self._resolve_under(value, roots, "image_path", must_exist=True)

    def _resolve_under(self, value: Any, roots: Any, field: str, must_exist: bool = False) -> Path:
        if not value:
            raise ValueError(f"{field} is required")
        path = Path(str(value))
        if not path.is_absolute():
            path = self.project_root / path
        path = path.resolve()
        root_list = list(roots) if isinstance(roots, (list, tuple, set)) else [roots]
        if not any(path.is_relative_to(Path(root).resolve()) for root in root_list):
            raise ValueError(f"{field} is outside the allowed workspace")
        if must_exist and not path.is_file():
            raise FileNotFoundError(f"{field} does not exist: {path}")
        return path

    @staticmethod
    def _file_summary(path: Path) -> dict[str, Any] | None:
        if not path.is_file():
            return None
        stat = path.stat()
        return {
            "path": str(path),
            "name": path.name,
            "size_bytes": stat.st_size,
            "modified_at": datetime.fromtimestamp(stat.st_mtime, timezone.utc).isoformat(),
        }

    @staticmethod
    def _sha256(path: Path) -> str:
        digest = hashlib.sha256()
        with path.open("rb") as stream:
            for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                digest.update(chunk)
        return digest.hexdigest()

    @staticmethod
    def _tail(path: Path, line_count: int) -> str:
        if line_count <= 0 or not path.is_file():
            return ""
        lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
        return "\n".join(lines[-line_count:])

    @staticmethod
    def _bounded_int(value: Any, default: int, minimum: int, maximum: int) -> int:
        if value is None:
            return default
        number = int(value)
        if number < minimum or number > maximum:
            raise ValueError(f"value {number} is outside [{minimum}, {maximum}]")
        return number

    @staticmethod
    def _bounded_float(value: Any, default: float, minimum: float, maximum: float) -> float:
        if value is None:
            return default
        number = float(value)
        if number < minimum or number > maximum:
            raise ValueError(f"value {number} is outside [{minimum}, {maximum}]")
        return number

    @staticmethod
    def _bounded_bool(value: Any, default: bool) -> bool:
        if value is None:
            return default
        if not isinstance(value, bool):
            raise ValueError("boolean argument expected")
        return value

    @staticmethod
    def _job_id(value: Any) -> str:
        job_id = str(value or "").strip()
        if not job_id or any(char not in "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-_" for char in job_id):
            raise ValueError("invalid job_id")
        return job_id
