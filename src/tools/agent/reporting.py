"""Detailed Feishu card formatting and safe archive extraction for Agent tools."""

from __future__ import annotations

import re
import tarfile
import zipfile
from collections import Counter
from pathlib import Path, PurePosixPath
from typing import Any


SUPPORTED_IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".bmp", ".tif", ".tiff"}
SUPPORTED_ARCHIVE_SUFFIXES = (".zip", ".tar", ".tar.gz", ".tgz")
MAX_ARCHIVE_BYTES = 30 * 1024 * 1024
MAX_ARCHIVE_IMAGE_BYTES = 20 * 1024 * 1024
MAX_ARCHIVE_TOTAL_BYTES = 256 * 1024 * 1024
MAX_CARD_BYTES = 18 * 1024
MAX_BATCH_CARD_ITEMS = 15
DOCUMENT_TABLE_CHUNK_ROWS = 20

DEFECT_CLASS_ZH = {
    "crazing": "裂纹",
    "inclusion": "夹杂物",
    "patches": "表面补丁",
    "pitted_surface": "点蚀面",
    "scratches": "划痕",
    "rolled-in_scale": "轧入氧化皮",
}
SEVERITY_ZH = {
    "minor": "轻微",
    "moderate": "中等",
    "severe": "严重",
    "unknown": "未知",
}
RISK_LEVEL_ZH = {
    "low": "低",
    "medium": "中",
    "high": "高",
    "unknown": "未知",
}
OVERALL_STATUS_ZH = {
    "completed_high_confidence": "高置信度完成",
    "completed_medium_confidence": "中等置信度完成",
    "needs_review": "需要人工复核",
    "gateway_failed": "输入校验失败",
    "pending": "待处理",
}
METHOD_ZH = {
    "resnet": "ResNet-50 小模型",
    "resnet_primary": "ResNet-50 主模型",
    "clip": "CLIP 零样本",
    "clip_fallback": "CLIP 备选结果",
    "both": "ResNet-50 + CLIP 双模型",
    "low_confidence": "低置信度降级结果",
    "fallback": "降级结果",
}
UNCERTAINTY_ZH = {
    "low_classification_confidence": "分类置信度偏低",
    "model_disagreement": "ResNet 与 CLIP 结论不一致",
    "gate1_failed": "预处理质量门禁未通过",
    "gate2_failed": "分类置信度门禁未通过",
    "severe_defect": "严重缺陷，需重点处理",
    "aggregation_fallback": "聚合阶段使用了降级结果",
}


def is_archive_path(path: str | Path) -> bool:
    return str(path).lower().endswith(SUPPORTED_ARCHIVE_SUFFIXES)


def _clean_text(value: Any, fallback: str = "未提供") -> str:
    text = " ".join(str(value or "").split()).replace("`", "'")
    return text[:180] if text else fallback


def _pct(value: Any) -> str:
    try:
        return f"{float(value) * 100:.2f}%"
    except (TypeError, ValueError):
        return "0.00%"


def _number(value: Any, suffix: str = "", digits: int = 2) -> str:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return f"0{suffix}"
    if digits == 0:
        return f"{int(round(number))}{suffix}"
    return f"{number:.{digits}f}{suffix}"


def _class_label(class_name: Any) -> str:
    name = str(class_name or "").strip()
    if not name:
        return "未识别"
    return f"{name}（{DEFECT_CLASS_ZH.get(name, '未知类别')}）"


def _severity_label(value: Any) -> str:
    key = str(value or "unknown")
    return f"{SEVERITY_ZH.get(key, key or '未知')}（{key or 'unknown'}）"


def _risk_label(value: Any) -> str:
    key = str(value or "unknown")
    return f"{RISK_LEVEL_ZH.get(key, key or '未知')}（{key or 'unknown'}）"


def _overall_label(value: Any) -> str:
    key = str(value or "pending")
    return OVERALL_STATUS_ZH.get(key, key or "待处理")


def _method_label(value: Any) -> str:
    key = str(value or "resnet")
    return METHOD_ZH.get(key, key or "ResNet-50 小模型")


def _gate_label(passed: Any) -> str:
    return "通过" if bool(passed) else "未通过"


def _uncertainty_label(flags: Any) -> str:
    if not flags:
        return "无"
    if isinstance(flags, str):
        flags = [flags]
    labels = [UNCERTAINTY_ZH.get(str(flag), str(flag)) for flag in flags if str(flag).strip()]
    return "；".join(labels) if labels else "无"


def _table_cell(value: Any, fallback: str = "-") -> str:
    return _clean_text(value, fallback).replace("|", "/").replace("\n", " ")


def _short_cell(value: Any, limit: int = 28) -> str:
    text = _table_cell(value)
    return text if len(text) <= limit else text[: limit - 1] + "…"


def _markdown_table(headers: list[str], rows: list[list[str]]) -> list[str]:
    lines = [
        "| " + " | ".join(headers) + " |",
        "| " + " | ".join("---" for _ in headers) + " |",
    ]
    for row in rows:
        lines.append("| " + " | ".join(row) + " |")
    return lines


def _step_dict(result: dict[str, Any], name: str) -> dict[str, Any]:
    steps = result.get("steps")
    if not isinstance(steps, dict):
        return {}
    value = steps.get(name)
    return value if isinstance(value, dict) else {}


def _classification_parts(result: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any]]:
    skill2 = _step_dict(result, "skill2_classify")
    resnet = skill2.get("resnet")
    clip = skill2.get("clip")
    resnet = resnet if isinstance(resnet, dict) else {}
    clip = clip if isinstance(clip, dict) else {}
    if result.get("classification_method") == "clip_fallback" and clip:
        main = clip
    elif resnet:
        main = resnet
    else:
        main = clip
    return resnet, clip, main


def _all_probabilities(result: dict[str, Any]) -> dict[str, float]:
    direct = result.get("all_probs")
    if isinstance(direct, dict) and direct:
        source = direct
    else:
        resnet, clip, main = _classification_parts(result)
        source = main.get("all_probs") or resnet.get("all_probs") or clip.get("all_probs") or {}
    values: dict[str, float] = {}
    if isinstance(source, dict):
        for key, value in source.items():
            try:
                values[str(key)] = float(value)
            except (TypeError, ValueError):
                continue
    return values


def compact_pipeline_result(result: dict[str, Any]) -> dict[str, Any]:
    """Keep the detailed analysis fields while excluding bulky image/step payloads."""
    resnet, clip, main = _classification_parts(result)
    probabilities = _all_probabilities(result)
    skill1 = _step_dict(result, "skill1_preprocess")
    compact: dict[str, Any] = {
        "filename": result.get("filename", ""),
        "source": result.get("source", ""),
        "defect_class": result.get("defect_class", main.get("predicted_class", "")),
        "classification_confidence": result.get(
            "classification_confidence",
            main.get("confidence", 0),
        ),
        "calibrated_confidence": result.get(
            "calibrated_confidence",
            result.get("classification_confidence", main.get("confidence", 0)),
        ),
        "classification_method": result.get("classification_method", result.get("method", "")),
        "resnet_class": result.get("resnet_class", resnet.get("predicted_class", "")),
        "resnet_confidence": result.get("resnet_confidence", resnet.get("confidence", 0)),
        "clip_class": result.get("clip_class", clip.get("predicted_class", "")),
        "clip_confidence": result.get("clip_confidence", clip.get("confidence", 0)),
        "all_probs": probabilities,
        "severity": result.get("severity", "unknown"),
        "risk_level": result.get("risk_level", "unknown"),
        "area_ratio": result.get("area_ratio", 0),
        "bbox_count": result.get("bbox_count", 0),
        "recommendation": result.get("recommendation", "请人工复核"),
        "calibration_applied": result.get("calibration_applied", False),
        "calibration_notes": result.get("calibration_notes", ""),
        "gate1_passed": result.get("gate1_passed", False),
        "gate2_passed": result.get("gate2_passed", False),
        "overall_status": result.get("overall_status", "pending"),
        "uncertainty_flags": result.get("uncertainty_flags", []),
        "image_width": result.get("image_width", 0),
        "image_height": result.get("image_height", 0),
        "file_size_kb": result.get("file_size_kb", 0),
        "preprocess_status": result.get("preprocess_status", ""),
        "processed_size": result.get("processed_size", []),
        "preprocess_time_ms": result.get("preprocess_time_ms", 0),
        "pipeline_time_ms": result.get("pipeline_time_ms", 0),
        "dpi": skill1.get("dpi", result.get("dpi", "")),
    }
    if result.get("error"):
        compact["error"] = result["error"]
    if main.get("error"):
        compact["error"] = main["error"]
    return compact


def _format_probabilities(probabilities: dict[str, float]) -> list[str]:
    if not probabilities:
        return ["- 类别概率：未提供"]
    lines = ["- 类别概率："]
    for class_name, probability in sorted(probabilities.items(), key=lambda item: item[1], reverse=True):
        lines.append(f"  - {_class_label(class_name)}：{_pct(probability)}")
    return lines


def _probability_table(probabilities: dict[str, float]) -> list[str]:
    if not probabilities:
        return ["未提供类别概率。"]
    rows = [
        [_table_cell(_class_label(class_name)), _pct(probability)]
        for class_name, probability in sorted(probabilities.items(), key=lambda item: item[1], reverse=True)
    ]
    return _markdown_table(["缺陷类别", "概率"], rows)


def _format_model_comparison(result: dict[str, Any]) -> list[str]:
    resnet_class = str(result.get("resnet_class") or "").strip()
    clip_class = str(result.get("clip_class") or "").strip()
    lines = ["- ResNet-50："]
    if resnet_class:
        lines[-1] += f"{_class_label(resnet_class)}，置信度 {_pct(result.get('resnet_confidence'))}"
    else:
        lines[-1] += "未产生结果"
    lines.append("- CLIP：")
    if clip_class:
        lines[-1] += f"{_class_label(clip_class)}，置信度 {_pct(result.get('clip_confidence'))}"
    else:
        lines[-1] += "未启用或无结果"
    if resnet_class and clip_class:
        lines.append(f"- 模型一致性：{'一致' if resnet_class == clip_class else '不一致，建议人工复核'}")
    return lines


def build_single_card(result: dict[str, Any]) -> str:
    """Build a detailed Markdown result card for one image."""
    compact = compact_pipeline_result(result)
    filename = _clean_text(compact.get("filename"), "未命名图片")
    defect_class = compact.get("defect_class")
    width = _number(compact.get("image_width"), " px", 0)
    height = _number(compact.get("image_height"), " px", 0)
    processed_size = compact.get("processed_size") if isinstance(compact.get("processed_size"), list) else []
    processed = f"{processed_size[0]} × {processed_size[1]} px" if len(processed_size) >= 2 else "未提供"
    dpi = _number(compact.get("dpi"), "", 1) if compact.get("dpi") not in (None, "") else "未提供"

    lines = [
        "## 磁痕检测分析结果",
        "",
        "### 基础结果",
        "",
        *_markdown_table(
            ["项目", "结果"],
            [
                ["文件", f"`{_table_cell(filename)}`"],
                ["总体状态", _overall_label(compact.get("overall_status"))],
                ["最终分类", _class_label(defect_class)],
                ["原始置信度", _pct(compact.get("classification_confidence"))],
                ["校准后置信度", _pct(compact.get("calibrated_confidence"))],
                ["判定方式", _method_label(compact.get("classification_method"))],
            ],
        ),
        "",
        "### 严重程度与风险",
        "",
        *_markdown_table(
            ["项目", "结果"],
            [
                ["严重程度", _severity_label(compact.get("severity"))],
                ["风险等级", _risk_label(compact.get("risk_level"))],
                ["缺陷面积占比", _pct(compact.get("area_ratio"))],
                ["缺陷区域数量", _number(compact.get("bbox_count"), " 个", 0)],
                ["处置建议", _table_cell(compact.get("recommendation"), "请人工复核")],
            ],
        ),
        "",
        "### 分类概率",
        "",
        *_probability_table(compact.get("all_probs") or {}),
        "",
        "### 模型对比",
        *_format_model_comparison(compact),
        "",
        "### 图像与预处理",
        "",
        *_markdown_table(
            ["项目", "结果"],
            [
                ["原始尺寸", f"{width} × {height}"],
                ["文件大小", _number(compact.get("file_size_kb"), " KB", 1)],
                ["预处理状态", _table_cell(compact.get("preprocess_status"), "未知")],
                ["处理后尺寸", processed],
                ["DPI", dpi],
                ["预处理耗时", _number(compact.get("preprocess_time_ms"), " ms", 1)],
                ["流水线耗时", _number(compact.get("pipeline_time_ms"), " ms", 1)],
            ],
        ),
        "",
        "### 质量门禁与不确定性",
        f"- **预处理门禁：** {_gate_label(compact.get('gate1_passed'))}",
        f"- **分类置信度门禁：** {_gate_label(compact.get('gate2_passed'))}",
        f"- **不确定性标记：** {_uncertainty_label(compact.get('uncertainty_flags'))}",
        f"- **校准说明：** {_clean_text(compact.get('calibration_notes'), '未执行或未提供')}",
    ]
    if compact.get("error"):
        lines.extend(["", "### 异常信息", f"- {_clean_text(compact.get('error'))}"])
    lines.extend([
        "",
        "> 本结果由 ResNet-50 与规则流水线自动生成，仅作为辅助检测依据；低置信度、模型分歧或门禁失败时必须人工复核。",
    ])
    return _bound_markdown("\n".join(lines))


def build_batch_card(
    archive_name: str,
    results: list[dict[str, Any]],
    errors: list[dict[str, Any]],
    skipped_count: int,
    method: str,
    duration_ms: float,
) -> str:
    """Build a detailed but payload-bounded Markdown result card for a batch."""
    class_counts = Counter(str(item.get("defect_class") or "unknown") for item in results)
    risk_counts = Counter(str(item.get("risk_level") or "unknown") for item in results)
    risk_order = {"high": 3, "medium": 2, "low": 1}
    ordered = sorted(
        results,
        key=lambda item: (
            risk_order.get(str(item.get("risk_level") or ""), 0),
            float(item.get("classification_confidence") or 0),
        ),
        reverse=True,
    )
    class_summary = "；".join(
        f"{_class_label(name)} {count} 张" for name, count in class_counts.most_common()
    ) or "无成功结果"
    risk_summary = "；".join(
        f"{_risk_label(name)} {count} 张" for name, count in risk_counts.most_common()
    ) or "无成功结果"
    high_risk = sum(1 for item in results if item.get("risk_level") == "high")
    severe = sum(1 for item in results if item.get("severity") == "severe")

    lines = [
        "## 磁痕检测批量分析结果",
        "",
        "### 批量概览",
        "",
        *_markdown_table(
            ["指标", "结果"],
            [
                ["压缩包", f"`{_table_cell(archive_name, '未命名压缩包')}`"],
                ["检测方式", _method_label(method)],
                ["成功处理", f"{len(results)} 张"],
                ["失败", f"{len(errors)} 张"],
                ["跳过/未处理", f"{skipped_count} 张"],
                ["高风险", f"{high_risk} 张"],
                ["严重缺陷", f"{severe} 张"],
                ["类别分布", _table_cell(class_summary)],
                ["风险分布", _table_cell(risk_summary)],
                ["总耗时", _number(duration_ms, " ms", 1)],
            ],
        ),
        "",
    ]
    if high_risk or severe:
        lines.append("> 检测到高风险或严重缺陷图片，建议优先人工复核并安排处置。")
        lines.append("")

    if ordered:
        lines.append("## 重点图片详细结果")
        lines.append("")
        focus_rows = [
            [
                str(index),
                f"`{_table_cell(item.get('filename'), '未命名图片')}`",
                _table_cell(_class_label(item.get("defect_class"))),
                _pct(item.get("classification_confidence")),
                _table_cell(_risk_label(item.get("risk_level"))),
                _short_cell(item.get("recommendation"), 24),
            ]
            for index, item in enumerate(ordered[:MAX_BATCH_CARD_ITEMS], 1)
        ]
        lines.extend(_markdown_table(["#", "文件", "分类", "置信度", "风险", "处置建议"], focus_rows))
        lines.append("")
        remaining = ordered[MAX_BATCH_CARD_ITEMS:]
        if remaining:
            lines.append(f"## 其余 {len(remaining)} 张摘要")
            lines.append("")
            remaining_rows = [
                [
                    str(index),
                    f"`{_table_cell(item.get('filename'), '未命名图片')}`",
                    _table_cell(_class_label(item.get("defect_class"))),
                    _pct(item.get("classification_confidence")),
                    _table_cell(_risk_label(item.get("risk_level"))),
                ]
                for index, item in enumerate(remaining[:30], MAX_BATCH_CARD_ITEMS + 1)
            ]
            lines.extend(_markdown_table(["#", "文件", "分类", "置信度", "风险"], remaining_rows))
            if len(remaining) > 30:
                lines.append(f"- 其余 {len(remaining) - 30} 张请查看完整工具返回 JSON。")
            lines.append("")

    if errors:
        lines.append("## 失败文件")
        lines.append("")
        error_rows = [
            [
                f"`{_table_cell(item.get('filename'), '未命名图片')}`",
                _short_cell(item.get("error"), 48),
            ]
            for item in errors[:20]
        ]
        lines.extend(_markdown_table(["文件", "错误"], error_rows))
        if len(errors) > 20:
            lines.append(f"- 其余 {len(errors) - 20} 个失败项请查看完整工具返回 JSON。")
        lines.append("")

    lines.append("> 批量结果由自动流水线生成，高风险、严重缺陷、低置信度或门禁失败的图片必须人工复核。")
    return _bound_markdown("\n".join(lines))


def _full_item_lines(index: int, result: dict[str, Any]) -> list[str]:
    filename = _clean_text(result.get("filename"), f"图片 {index}")
    probabilities = _all_probabilities(result)
    processed_size = result.get("processed_size") if isinstance(result.get("processed_size"), list) else []
    processed = f"{processed_size[0]} × {processed_size[1]} px" if len(processed_size) >= 2 else "未提供"
    dpi = _number(result.get("dpi"), "", 1) if result.get("dpi") not in (None, "") else "未提供"
    lines = [
        f"### {index}. `{filename}`",
        "",
        f"- **总体状态：** {_overall_label(result.get('overall_status'))}",
        f"- **最终分类：** {_class_label(result.get('defect_class'))}",
        f"- **原始置信度：** {_pct(result.get('classification_confidence'))}",
        f"- **校准后置信度：** {_pct(result.get('calibrated_confidence'))}",
        f"- **判定方式：** {_method_label(result.get('classification_method'))}",
        f"- **严重程度：** {_severity_label(result.get('severity'))}",
        f"- **风险等级：** {_risk_label(result.get('risk_level'))}",
        f"- **缺陷面积占比：** {_pct(result.get('area_ratio'))}",
        f"- **缺陷区域数量：** {_number(result.get('bbox_count'), ' 个', 0)}",
        f"- **处置建议：** {_clean_text(result.get('recommendation'), '请人工复核')}",
        f"- **图像尺寸：** {_number(result.get('image_width'), ' px', 0)} × {_number(result.get('image_height'), ' px', 0)}",
        f"- **文件大小：** {_number(result.get('file_size_kb'), ' KB', 1)}",
        f"- **预处理状态：** {_clean_text(result.get('preprocess_status'), '未知')}",
        f"- **处理后尺寸：** {processed}",
        f"- **DPI：** {dpi}",
        f"- **预处理耗时：** {_number(result.get('preprocess_time_ms'), ' ms', 1)}",
        f"- **流水线耗时：** {_number(result.get('pipeline_time_ms'), ' ms', 1)}",
        f"- **预处理门禁：** {_gate_label(result.get('gate1_passed'))}",
        f"- **分类置信度门禁：** {_gate_label(result.get('gate2_passed'))}",
        f"- **不确定性标记：** {_uncertainty_label(result.get('uncertainty_flags'))}",
        f"- **校准说明：** {_clean_text(result.get('calibration_notes'), '未执行或未提供')}",
        "",
        "#### 分类概率",
        *_format_probabilities(probabilities),
        "",
        "#### 模型对比",
        *_format_model_comparison(result),
    ]
    if result.get("error"):
        lines.extend(["", f"- **异常信息：** {_clean_text(result.get('error'))}"])
    return lines


def build_batch_document(
    archive_name: str,
    results: list[dict[str, Any]],
    errors: list[dict[str, Any]],
    skipped_count: int,
    method: str,
    duration_ms: float,
    generated_at: str = "",
) -> str:
    """Build the complete Markdown report written into a Feishu document."""
    class_counts = Counter(str(item.get("defect_class") or "unknown") for item in results)
    risk_order = {"high": 3, "medium": 2, "low": 1}
    ordered = sorted(
        results,
        key=lambda item: (
            risk_order.get(str(item.get("risk_level") or ""), 0),
            float(item.get("classification_confidence") or 0),
        ),
        reverse=True,
    )
    high_risk = sum(1 for item in results if item.get("risk_level") == "high")
    severe = sum(1 for item in results if item.get("severity") == "severe")
    class_summary = "；".join(
        f"{_class_label(name)} {count} 张" for name, count in class_counts.most_common()
    ) or "无成功结果"

    lines = [
        "# 磁痕检测批量分析报告",
        "",
        "## 批次概览",
        "",
        *_markdown_table(
            ["指标", "结果"],
            [
                ["压缩包/批次", f"`{_table_cell(archive_name, '未命名压缩包')}`"],
                ["生成时间", _table_cell(generated_at, "未提供")],
                ["检测方式", _method_label(method)],
                ["成功处理", f"{len(results)} 张"],
                ["失败", f"{len(errors)} 张"],
                ["跳过/未处理", f"{skipped_count} 张"],
                ["高风险", f"{high_risk} 张"],
                ["严重缺陷", f"{severe} 张"],
                ["类别分布", _table_cell(class_summary)],
                ["总耗时", _number(duration_ms, " ms", 1)],
            ],
        ),
        "",
    ]
    if high_risk or severe:
        lines.extend([
            "> 检测到高风险或严重缺陷图片，建议优先人工复核并安排处置。",
            "",
        ])

    lines.extend(["## 图片结果总览", ""])
    if ordered:
        overview_rows = [
            [
                str(index),
                f"`{_table_cell(item.get('filename'), '未命名图片')}`",
                _table_cell(_class_label(item.get("defect_class"))),
                _pct(item.get("classification_confidence")),
                _table_cell(_severity_label(item.get("severity"))),
                _table_cell(_risk_label(item.get("risk_level"))),
                _short_cell(item.get("recommendation"), 24),
            ]
            for index, item in enumerate(ordered, 1)
        ]
        overview_headers = ["#", "文件", "分类", "置信度", "严重程度", "风险", "处置建议"]
        for offset in range(0, len(overview_rows), DOCUMENT_TABLE_CHUNK_ROWS):
            chunk = overview_rows[offset:offset + DOCUMENT_TABLE_CHUNK_ROWS]
            if len(overview_rows) > DOCUMENT_TABLE_CHUNK_ROWS:
                lines.extend([f"### 总览 {offset + 1}-{offset + len(chunk)}", ""])
            lines.extend(_markdown_table(overview_headers, chunk))
            lines.append("")
        lines.extend(["", "## 全部图片详细结果", ""])
        for index, item in enumerate(ordered, 1):
            lines.extend(_full_item_lines(index, item))
            lines.append("")
    else:
        lines.extend(["没有成功分析的图片。", ""])

    if errors:
        lines.extend(["## 失败文件", ""])
        error_rows = [
            [
                f"`{_table_cell(item.get('filename'), '未命名图片')}`",
                _short_cell(item.get("error"), 80),
            ]
            for item in errors
        ]
        for offset in range(0, len(error_rows), DOCUMENT_TABLE_CHUNK_ROWS):
            chunk = error_rows[offset:offset + DOCUMENT_TABLE_CHUNK_ROWS]
            if len(error_rows) > DOCUMENT_TABLE_CHUNK_ROWS:
                lines.extend([f"### 失败 {offset + 1}-{offset + len(chunk)}", ""])
            lines.extend(_markdown_table(["文件", "错误"], chunk))
            lines.append("")
        lines.append("")

    lines.append("> 本报告由自动检测流水线生成，仅作为辅助检测依据；高风险、严重缺陷、低置信度或门禁失败的结果必须人工复核。")
    return "\n".join(lines)


def _bound_markdown(markdown: str, max_bytes: int = MAX_CARD_BYTES) -> str:
    encoded = markdown.encode("utf-8")
    if len(encoded) <= max_bytes:
        return markdown
    suffix = "\n\n> 结果较多，卡片内容已截断；完整数据请查看工具返回 JSON。"
    budget = max(0, max_bytes - len(suffix.encode("utf-8")))
    return encoded[:budget].decode("utf-8", errors="ignore").rstrip() + suffix


def _safe_archive_name(raw_name: str) -> str | None:
    normalized = raw_name.replace("\\", "/").lstrip("/")
    if not normalized or re.match(r"^[A-Za-z]:", normalized):
        return None
    parts = PurePosixPath(normalized).parts
    if not parts or any(part in ("..", "__MACOSX") for part in parts):
        return None
    if any(part == ".DS_Store" for part in parts):
        return None
    return "/".join(part for part in parts if part not in ("", "."))


def _is_supported_image_name(name: str) -> bool:
    return Path(name).suffix.lower() in SUPPORTED_IMAGE_EXTENSIONS


def extract_images_from_archive(
    archive_path: str | Path,
    max_images: int = 200,
) -> tuple[list[tuple[str, bytes]], int]:
    """Read supported images from zip/tar without extracting files to disk."""
    path = Path(archive_path)
    if not path.is_file():
        raise FileNotFoundError(f"Archive not found: {path}")
    if not is_archive_path(path):
        raise ValueError("Only .zip, .tar, .tar.gz, and .tgz archives are supported")
    if path.stat().st_size > MAX_ARCHIVE_BYTES:
        raise ValueError("Archive exceeds the 30 MB attachment limit")

    items: list[tuple[str, bytes]] = []
    skipped = 0
    total_bytes = 0
    lower_name = path.name.lower()
    if lower_name.endswith(".zip"):
        try:
            with zipfile.ZipFile(path) as archive:
                members = sorted(archive.infolist(), key=lambda item: item.filename)
                for info in members:
                    if info.is_dir():
                        continue
                    safe_name = _safe_archive_name(info.filename)
                    if not safe_name or not _is_supported_image_name(safe_name):
                        skipped += 1
                        continue
                    if len(items) >= max_images:
                        skipped += 1
                        continue
                    if info.file_size <= 0 or info.file_size > MAX_ARCHIVE_IMAGE_BYTES:
                        skipped += 1
                        continue
                    with archive.open(info, "r") as stream:
                        data = stream.read(MAX_ARCHIVE_IMAGE_BYTES + 1)
                    if not data or len(data) > MAX_ARCHIVE_IMAGE_BYTES:
                        skipped += 1
                        continue
                    if total_bytes + len(data) > MAX_ARCHIVE_TOTAL_BYTES:
                        raise ValueError("Uncompressed images exceed the 256 MB safety limit")
                    total_bytes += len(data)
                    items.append((safe_name, data))
        except zipfile.BadZipFile as exc:
            raise ValueError(f"Invalid ZIP archive: {exc}") from exc
        return items, skipped

    try:
        with tarfile.open(path, "r:*") as archive:
            members = sorted(archive.getmembers(), key=lambda item: item.name)
            for member in members:
                if not member.isfile():
                    continue
                safe_name = _safe_archive_name(member.name)
                if not safe_name or not _is_supported_image_name(safe_name):
                    skipped += 1
                    continue
                if len(items) >= max_images:
                    skipped += 1
                    continue
                if member.size <= 0 or member.size > MAX_ARCHIVE_IMAGE_BYTES:
                    skipped += 1
                    continue
                stream = archive.extractfile(member)
                if stream is None:
                    skipped += 1
                    continue
                with stream:
                    data = stream.read(MAX_ARCHIVE_IMAGE_BYTES + 1)
                if not data or len(data) > MAX_ARCHIVE_IMAGE_BYTES:
                    skipped += 1
                    continue
                if total_bytes + len(data) > MAX_ARCHIVE_TOTAL_BYTES:
                    raise ValueError("Uncompressed images exceed the 256 MB safety limit")
                total_bytes += len(data)
                items.append((safe_name, data))
    except tarfile.TarError as exc:
        raise ValueError(f"Invalid TAR archive: {exc}") from exc
    return items, skipped
