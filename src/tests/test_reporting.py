from __future__ import annotations

import re
import tempfile
import unittest
import zipfile
from pathlib import Path

from src.tools.agent.reporting import (
    MAX_CARD_BYTES,
    build_batch_card,
    build_batch_document,
    build_single_card,
    extract_images_from_archive,
)


def sample_result(filename: str, risk_level: str = "medium") -> dict:
    probabilities = {
        "crazing": 0.993,
        "inclusion": 0.003,
        "patches": 0.001,
        "pitted_surface": 0.001,
        "scratches": 0.001,
        "rolled-in_scale": 0.001,
    }
    return {
        "filename": filename,
        "source": "agent_tool",
        "defect_class": "crazing",
        "classification_confidence": 0.993,
        "calibrated_confidence": 0.985,
        "classification_method": "resnet_primary",
        "resnet_class": "crazing",
        "resnet_confidence": 0.993,
        "clip_class": "crazing",
        "clip_confidence": 0.31,
        "severity": "minor",
        "risk_level": risk_level,
        "area_ratio": 0.12,
        "bbox_count": 2,
        "recommendation": "记录存档，缩短复检周期",
        "calibration_applied": True,
        "calibration_notes": "Temperature scaling (T=1.5); Class prior correction",
        "gate1_passed": True,
        "gate2_passed": True,
        "overall_status": "completed_high_confidence",
        "uncertainty_flags": [],
        "image_width": 200,
        "image_height": 200,
        "file_size_kb": 12.5,
        "preprocess_status": "success",
        "processed_size": [200, 200],
        "preprocess_time_ms": 3.2,
        "pipeline_time_ms": 42.1,
        "steps": {
            "skill1_preprocess": {"dpi": 96.0},
            "skill2_classify": {
                "resnet": {
                    "predicted_class": "crazing",
                    "confidence": 0.993,
                    "all_probs": probabilities,
                },
                "clip": {
                    "predicted_class": "crazing",
                    "confidence": 0.31,
                    "all_probs": probabilities,
                },
            },
        },
    }


class ReportingTest(unittest.TestCase):
    def test_extract_images_from_archive_filters_unsafe_and_non_image_entries(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            archive = Path(temp_dir) / "sample.zip"
            with zipfile.ZipFile(archive, "w") as stream:
                stream.writestr("folder/crazing_1.jpg", b"image-data")
                stream.writestr("__MACOSX/._crazing_1.jpg", b"junk")
                stream.writestr("../evil.jpg", b"junk")
                stream.writestr("readme.txt", b"text")
            items, skipped = extract_images_from_archive(archive)
        self.assertEqual([name for name, _ in items], ["folder/crazing_1.jpg"])
        self.assertGreaterEqual(skipped, 3)

    def test_single_card_contains_detailed_analysis_sections(self) -> None:
        card = build_single_card(sample_result("crazing_1.jpg"))
        for expected in (
            "磁痕检测分析结果",
            "crazing（裂纹）",
            "原始置信度",
            "校准后置信度",
            "类别概率",
            "模型对比",
            "严重程度与风险",
            "处置建议",
            "图像与预处理",
            "质量门禁与不确定性",
            "99.30%",
        ):
            self.assertIn(expected, card)
        self.assertEqual(card.count("| --- | --- |"), 4)

    def test_batch_card_is_bounded_and_document_contains_all_images(self) -> None:
        results = [
            sample_result(f"image-{index:03d}.jpg", "high" if index == 1 else "low")
            for index in range(1, 26)
        ]
        card = build_batch_card(
            archive_name="batch.zip",
            results=results,
            errors=[{"filename": "bad.jpg", "error": "decode failed"}],
            skipped_count=2,
            method="resnet",
            duration_ms=123.4,
        )
        document = build_batch_document(
            archive_name="batch.zip",
            results=results,
            errors=[{"filename": "bad.jpg", "error": "decode failed"}],
            skipped_count=2,
            method="resnet",
            duration_ms=123.4,
            generated_at="2026-12-22T00:00:00+00:00",
        )
        self.assertLessEqual(len(card.encode("utf-8")), MAX_CARD_BYTES)
        self.assertIn("磁痕检测批量分析结果", card)
        self.assertIn("高风险", card)
        self.assertIn("重点图片详细结果", card)
        self.assertIn("失败文件", card)
        self.assertIn("全部图片详细结果", document)
        self.assertIn("### 总览 1-20", document)
        self.assertIn("### 总览 21-25", document)
        self.assertEqual(len(re.findall(r"(?m)^### \d+\. ", document)), 25)


if __name__ == "__main__":
    unittest.main()
