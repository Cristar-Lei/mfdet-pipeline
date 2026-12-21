"""File-backed persistence for Agent jobs, reports, and deployment records."""

from __future__ import annotations

import json
import os
import tempfile
import threading
import uuid
from pathlib import Path
from typing import Any

from .models import AgentJob, JobStatus, utc_now


class AgentStore:
    def __init__(self, project_root: str | Path):
        self.project_root = Path(project_root).resolve()
        configured = os.environ.get("MFDET_AGENT_STATE_DIR", "").strip()
        self.root = Path(configured).resolve() if configured else self.project_root / ".mfdet" / "agent"
        self.jobs_dir = self.root / "jobs"
        self.logs_dir = self.root / "logs"
        self.reports_dir = self.root / "reports"
        self.deployments_dir = self.root / "deployments"
        self.backups_dir = self.root / "backups"
        for directory in (
            self.jobs_dir,
            self.logs_dir,
            self.reports_dir,
            self.deployments_dir,
            self.backups_dir,
        ):
            directory.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()

    def _atomic_json(self, path: Path, payload: Any) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        fd, temporary = tempfile.mkstemp(prefix=path.name + ".", suffix=".tmp", dir=str(path.parent))
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as stream:
                json.dump(payload, stream, ensure_ascii=False, indent=2)
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(temporary, path)
        finally:
            if os.path.exists(temporary):
                os.unlink(temporary)

    def job_file(self, job_id: str) -> Path:
        return self.jobs_dir / f"{job_id}.json"

    def log_file(self, job_id: str) -> Path:
        return self.logs_dir / f"{job_id}.log"

    def create_job(
        self,
        tool: str,
        arguments: dict[str, Any],
        owner: str | None = None,
        context: dict[str, Any] | None = None,
    ) -> AgentJob:
        job_id = f"job-{uuid.uuid4().hex[:16]}"
        job = AgentJob(
            id=job_id,
            tool=tool,
            arguments=arguments,
            owner=owner,
            context=context or {},
            log_file=str(self.log_file(job_id)),
        )
        self.save_job(job)
        return job

    def save_job(self, job: AgentJob) -> AgentJob:
        with self._lock:
            self._atomic_json(self.job_file(job.id), job.to_dict())
        return job

    def get_job(self, job_id: str) -> AgentJob | None:
        path = self.job_file(job_id)
        if not path.is_file():
            return None
        try:
            with path.open("r", encoding="utf-8") as stream:
                return AgentJob.from_dict(json.load(stream))
        except Exception:
            return None

    def update_job(self, job_id: str, **changes: Any) -> AgentJob:
        with self._lock:
            job = self.get_job(job_id)
            if job is None:
                raise FileNotFoundError(f"Agent job not found: {job_id}")
            for key, value in changes.items():
                if hasattr(job, key):
                    setattr(job, key, value)
            self.save_job(job)
            return job

    def list_jobs(self, limit: int = 50) -> list[AgentJob]:
        jobs: list[AgentJob] = []
        for path in self.jobs_dir.glob("*.json"):
            try:
                with path.open("r", encoding="utf-8") as stream:
                    jobs.append(AgentJob.from_dict(json.load(stream)))
            except Exception:
                continue
        jobs.sort(key=lambda item: item.created_at, reverse=True)
        return jobs[:max(1, min(limit, 200))]

    def job_summary(self) -> dict[str, int]:
        counts: dict[str, int] = {}
        for job in self.list_jobs(limit=200):
            counts[job.status] = counts.get(job.status, 0) + 1
        return counts

    def save_report(self, filename: str, payload: dict[str, Any], prefix: str = "") -> Path:
        stem = "".join(char if char.isalnum() or char in "-_" else "-" for char in filename)
        if prefix:
            stem = f"{prefix}-{stem}"
        path = self.reports_dir / f"{stem}.json"
        self._atomic_json(path, payload)
        return path

    def list_reports(self) -> list[dict[str, Any]]:
        reports = []
        for path in sorted(self.reports_dir.glob("*.json"), key=lambda item: item.stat().st_mtime, reverse=True):
            try:
                with path.open("r", encoding="utf-8") as stream:
                    payload = json.load(stream)
                reports.append({"path": str(path), **payload})
            except Exception:
                continue
        return reports

    def save_deployment(self, record: dict[str, Any]) -> Path:
        name = record.get("id") or f"deployment-{uuid.uuid4().hex[:12]}"
        path = self.deployments_dir / f"{name}.json"
        self._atomic_json(path, record)
        return path

    def list_deployments(self, limit: int = 20) -> list[dict[str, Any]]:
        records = []
        for path in sorted(self.deployments_dir.glob("*.json"), key=lambda item: item.stat().st_mtime, reverse=True):
            try:
                with path.open("r", encoding="utf-8") as stream:
                    records.append(json.load(stream))
            except Exception:
                continue
            if len(records) >= limit:
                break
        return records

    def mark_interrupted_jobs_failed(self) -> int:
        changed = 0
        for job in self.list_jobs(limit=200):
            if job.status in (JobStatus.QUEUED.value, JobStatus.RUNNING.value):
                job.status = JobStatus.FAILED.value
                job.error = "Agent worker was interrupted before completion"
                job.completed_at = utc_now()
                self.save_job(job)
                changed += 1
        return changed
