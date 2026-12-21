"""Subprocess worker for long-running Agent jobs."""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
import traceback
from pathlib import Path
from typing import Any

from src.paths import CHECKPOINTS_REL

from .models import JobStatus, utc_now
from .store import AgentStore


def log(message: str) -> None:
    print(f"[{utc_now()}] {message}", flush=True)


def run_training_job(store: AgentStore, job_id: str, arguments: dict[str, Any], project_root: Path) -> dict[str, Any]:
    from src.model.min_model.train_resnet import train

    checkpoint_rel = (CHECKPOINTS_REL / f"agent-{job_id}.pth").as_posix()
    history_rel = f".mfdet/agent/reports/{job_id}-training.json"
    checkpoint = project_root / checkpoint_rel
    history = project_root / history_rel
    checkpoint.parent.mkdir(parents=True, exist_ok=True)
    history.parent.mkdir(parents=True, exist_ok=True)

    def on_epoch(progress: dict[str, Any]) -> None:
        store.update_job(job_id, progress=progress)
        log(
            "epoch={epoch}/{epochs} train_acc={train_acc:.4f} "
            "val_acc={val_acc:.4f} loss={train_loss:.4f}".format(**progress)
        )

    best_acc = train(
        epochs=int(arguments["epochs"]),
        batch_size=int(arguments["batch_size"]),
        lr=float(arguments["learning_rate"]),
        checkpoint_path=str(checkpoint),
        history_path=str(history),
        pretrained=bool(arguments["pretrained"]),
        seed=int(arguments["seed"]),
        progress_callback=on_epoch,
    )
    if not checkpoint.is_file():
        raise RuntimeError("Training completed without producing a checkpoint")
    with history.open("r", encoding="utf-8") as stream:
        epochs = json.load(stream)
    return {
        "checkpoint": str(checkpoint),
        "checkpoint_relative": checkpoint_rel,
        "checkpoint_size_bytes": checkpoint.stat().st_size,
        "history_file": str(history),
        "epochs_completed": len(epochs),
        "best_val_acc": float(best_acc),
        "final": epochs[-1] if epochs else None,
    }


def run_evaluation_job(store: AgentStore, job_id: str, arguments: dict[str, Any], project_root: Path) -> dict[str, Any]:
    from src.model.min_model.evaluate_resnet import evaluate_checkpoint

    report_path = store.reports_dir / f"{job_id}-evaluation.json"

    def on_progress(progress: dict[str, Any]) -> None:
        store.update_job(job_id, progress=progress)
        if progress["completed"] == progress["total"] or progress["batch"] % 5 == 0:
            log("evaluated {completed}/{total}".format(**progress))

    report = evaluate_checkpoint(
        checkpoint_path=arguments["checkpoint"],
        manifest_path=arguments["manifest"],
        batch_size=int(arguments["batch_size"]),
        report_path=str(report_path),
        progress_callback=on_progress,
    )
    report["report_path"] = str(report_path)
    return report


def execute_job(project_root: Path, job_id: str) -> int:
    store = AgentStore(project_root)
    job = store.get_job(job_id)
    if job is None:
        print(f"Job not found: {job_id}", file=sys.stderr)
        return 2

    store.update_job(job_id, status=JobStatus.RUNNING.value, started_at=utc_now())
    started = time.perf_counter()
    log(f"job started job_id={job_id} tool={job.tool}")
    try:
        if job.tool == "mfdet.training_start":
            result = run_training_job(store, job_id, job.arguments, project_root)
        elif job.tool == "mfdet.evaluation_start":
            result = run_evaluation_job(store, job_id, job.arguments, project_root)
        else:
            raise ValueError(f"Unsupported asynchronous job tool: {job.tool}")
        result["worker_duration_ms"] = round((time.perf_counter() - started) * 1000, 2)
        store.update_job(
            job_id,
            status=JobStatus.COMPLETED.value,
            completed_at=utc_now(),
            result=result,
            error=None,
            progress={"completed": 1, "total": 1},
        )
        log(f"job completed job_id={job_id} duration_ms={result['worker_duration_ms']}")
        return 0
    except Exception as exc:
        traceback.print_exc()
        store.update_job(
            job_id,
            status=JobStatus.FAILED.value,
            completed_at=utc_now(),
            error=str(exc),
        )
        log(f"job failed job_id={job_id} error={exc}")
        return 1


def main() -> int:
    parser = argparse.ArgumentParser(description="MFDet Agent job worker")
    parser.add_argument("--job-id", required=True)
    args = parser.parse_args()
    project_root = Path(os.environ.get("MFDET_PROJECT_ROOT", ".")).resolve()
    if str(project_root) not in sys.path:
        sys.path.insert(0, str(project_root))
    os.chdir(project_root)
    return execute_job(project_root, args.job_id)


if __name__ == "__main__":
    raise SystemExit(main())
