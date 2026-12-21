"""Evaluate a ResNet-50 checkpoint on a manifest dataset."""

from __future__ import annotations

import argparse
import hashlib
import json
import time
from datetime import datetime, timezone
from pathlib import Path

import torch
import torch.nn as nn
from torch.utils.data import DataLoader
from torchvision import models, transforms

from .train_resnet import (
    DEFAULT_CHECKPOINT,
    DEFAULT_TEST_MANIFEST,
    DEFECT_CLASSES,
    DefectDataset,
    resolve_model_path,
)


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _build_model(device: str):
    model = models.resnet50(weights=None)
    model.fc = nn.Sequential(
        nn.Dropout(0.5),
        nn.Linear(model.fc.in_features, len(DEFECT_CLASSES)),
    )
    return model.to(device)


def _metrics(labels: list[int], predictions: list[int]) -> dict:
    class_count = len(DEFECT_CLASSES)
    confusion = [[0 for _ in range(class_count)] for _ in range(class_count)]
    for actual, predicted in zip(labels, predictions):
        confusion[actual][predicted] += 1

    per_class = {}
    precisions = []
    recalls = []
    f1_scores = []
    for class_index, class_name in enumerate(DEFECT_CLASSES):
        true_positive = confusion[class_index][class_index]
        false_positive = sum(
            confusion[row][class_index]
            for row in range(class_count)
            if row != class_index
        )
        false_negative = sum(
            confusion[class_index][column]
            for column in range(class_count)
            if column != class_index
        )
        precision = true_positive / (true_positive + false_positive) if true_positive + false_positive else 0.0
        recall = true_positive / (true_positive + false_negative) if true_positive + false_negative else 0.0
        f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
        precisions.append(precision)
        recalls.append(recall)
        f1_scores.append(f1)
        per_class[class_name] = {
            "precision": round(precision, 6),
            "recall": round(recall, 6),
            "f1": round(f1, 6),
            "support": sum(confusion[class_index]),
        }

    total = len(labels)
    correct = sum(1 for actual, predicted in zip(labels, predictions) if actual == predicted)
    return {
        "sample_count": total,
        "accuracy": round(correct / total, 6) if total else 0.0,
        "macro_precision": round(sum(precisions) / class_count, 6),
        "macro_recall": round(sum(recalls) / class_count, 6),
        "macro_f1": round(sum(f1_scores) / class_count, 6),
        "per_class": per_class,
        "confusion_matrix": confusion,
        "class_names": DEFECT_CLASSES,
    }


def evaluate_checkpoint(
    checkpoint_path: str | Path,
    manifest_path: str | Path = DEFAULT_TEST_MANIFEST,
    batch_size: int = 32,
    report_path: str | Path | None = None,
    progress_callback=None,
) -> dict:
    checkpoint = resolve_model_path(checkpoint_path).resolve()
    manifest = resolve_model_path(manifest_path).resolve()
    if not checkpoint.is_file():
        raise FileNotFoundError(f"Checkpoint not found: {checkpoint}")
    if not manifest.is_file():
        raise FileNotFoundError(f"Manifest not found: {manifest}")

    device = "cuda" if torch.cuda.is_available() else "cpu"
    transform = transforms.Compose([
        transforms.Resize((224, 224)),
        transforms.ToTensor(),
        transforms.Normalize([0.485, 0.456, 0.406], [0.229, 0.224, 0.225]),
    ])
    dataset = DefectDataset(str(manifest), transform)
    loader = DataLoader(dataset, batch_size=batch_size, shuffle=False, num_workers=0)

    model = _build_model(device)
    state = torch.load(str(checkpoint), map_location=device, weights_only=True)
    model.load_state_dict(state)
    model.eval()

    labels: list[int] = []
    predictions: list[int] = []
    started = time.perf_counter()
    with torch.no_grad():
        for batch_index, (images, batch_labels, _) in enumerate(loader, 1):
            logits = model(images.to(device))
            predicted = logits.argmax(dim=1).cpu().tolist()
            predictions.extend(predicted)
            labels.extend(batch_labels.tolist())
            if progress_callback:
                progress_callback({
                    "completed": len(labels),
                    "total": len(dataset),
                    "batch": batch_index,
                })

    report = {
        "schema_version": 1,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "checkpoint": str(checkpoint),
        "checkpoint_sha256": _sha256(checkpoint),
        "manifest": str(manifest),
        "device": device,
        "batch_size": batch_size,
        "duration_ms": round((time.perf_counter() - started) * 1000, 2),
        **_metrics(labels, predictions),
    }

    if report_path:
        destination = resolve_model_path(report_path)
        destination.parent.mkdir(parents=True, exist_ok=True)
        with destination.open("w", encoding="utf-8") as stream:
            json.dump(report, stream, ensure_ascii=False, indent=2)
        report["report_path"] = str(destination)
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description="Evaluate a ResNet-50 checkpoint")
    parser.add_argument("--checkpoint", default=DEFAULT_CHECKPOINT)
    parser.add_argument("--manifest", default=DEFAULT_TEST_MANIFEST)
    parser.add_argument("--batch-size", type=int, default=32)
    parser.add_argument("--report")
    args = parser.parse_args()
    result = evaluate_checkpoint(
        checkpoint_path=args.checkpoint,
        manifest_path=args.manifest,
        batch_size=args.batch_size,
        report_path=args.report,
    )
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
