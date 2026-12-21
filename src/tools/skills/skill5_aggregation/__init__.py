"""Skill 5: 结果聚合 (2.7)

功能：
- 汇集 Gateway + Skill 1~4 + Gate 1~2 的所有输出
- 多模型投票融合（优先 ResNet，fallback CLIP）
- 不确定性标记（置信度低、模型分歧、Gate 失败等）
- 输出结构化的最终检测报告（FinalReport dataclass）

投票策略：
1. ResNet 置信度 > 0.5 → 使用 ResNet 结果（准确率 99.3%）
2. CLIP 置信度 > 0.3 → 使用 CLIP 结果作为 fallback
3. 都很低 → 取两者中置信度较高的，标记 low_confidence
"""

from typing import Dict, List, Optional
from dataclasses import dataclass, field, asdict
import json


@dataclass
class FinalReport:
    """最终检测报告 dataclass

    包含从 Gateway 到 Skill 5 的所有关键信息，
    可通过 to_dict() / to_json() 序列化输出。
    """
    # ── 基本信息 ──
    filename: str = ""
    source: str = ""

    # ── Gateway 信息 ──
    image_width: int = 0
    image_height: int = 0
    file_size_kb: float = 0

    # ── Skill 1: 预处理 ──
    preprocess_status: str = ""       # success / partial / failed
    processed_size: list = field(default_factory=list)  # [width, height]
    preprocess_time_ms: float = 0

    # ── Skill 2: 分类 ──
    defect_class: str = ""            # 最终选定的缺陷类别
    defect_class_idx: int = -1        # 类别索引
    classification_confidence: float = 0  # 分类置信度
    classification_method: str = ""   # resnet_primary / clip_fallback / low_confidence
    clip_class: str = ""              # CLIP 预测结果
    clip_confidence: float = 0
    resnet_class: str = ""            # ResNet 预测结果
    resnet_confidence: float = 0

    # ── Skill 3: 严重程度 ──
    severity: str = ""                # minor / moderate / severe
    risk_level: str = ""              # low / medium / high
    area_ratio: float = 0             # 缺陷面积占比
    bbox_count: int = 0               # bbox 数量
    recommendation: str = ""          # 处置建议

    # ── Skill 4: 校准 ──
    calibration_applied: bool = False
    calibrated_confidence: float = 0  # 校准后置信度
    calibration_notes: str = ""

    # ── Gate 验证 ──
    gate1_passed: bool = False        # 预处理质量 Gate
    gate2_passed: bool = False        # 分类准确率 Gate

    # ── 总体 ──
    overall_status: str = "pending"   # completed_high_confidence / completed_medium_confidence / needs_review
    uncertainty_flags: list = field(default_factory=list)  # 不确定性标记列表
    pipeline_time_ms: float = 0       # 流水线总耗时

    def to_dict(self):
        """转换为 dict"""
        return asdict(self)

    def to_json(self, indent=2):
        """转换为 JSON 字符串"""
        return json.dumps(asdict(self), indent=indent, ensure_ascii=False)


def aggregate(
    filename: str,
    gateway_output: Dict,
    preprocess_result: Dict,
    classify_result: Dict,
    severity_result: Dict,
    calibration_result: Dict,
    gate1_result: Dict,
    gate2_result: Dict,
) -> FinalReport:
    """聚合所有 Skill 的输出为最终报告

    Args:
        filename: 文件名
        gateway_output: Gateway 输出（source, width, height, file_size_kb）
        preprocess_result: Skill 1 预处理结果
        classify_result: Skill 2 分类结果（含 clip 和 resnet 两个子结果）
        severity_result: Skill 3 严重程度评估结果
        calibration_result: Skill 4 校准结果
        gate1_result: Gate 1 验证结果（预处理质量）
        gate2_result: Gate 2 验证结果（分类准确率）

    Returns:
        FinalReport 结构化报告
    """
    report = FinalReport(filename=filename)

    # ── Gateway 信息 ──
    report.source = gateway_output.get("source", "")
    report.image_width = gateway_output.get("width", 0)
    report.image_height = gateway_output.get("height", 0)
    report.file_size_kb = gateway_output.get("file_size_kb", 0)

    # ── Skill 1: 预处理结果 ──
    report.preprocess_status = preprocess_result.get("status", "")
    report.processed_size = preprocess_result.get("processed_size", [])
    report.preprocess_time_ms = preprocess_result.get("processing_time_ms", 0)

    # ── Skill 2: 多模型投票 ──
    # 提取 CLIP 和 ResNet 各自的预测结果
    clip_result = classify_result.get("clip", {})
    resnet_result = classify_result.get("resnet", {})
    report.clip_class = clip_result.get("predicted_class", "")
    report.clip_confidence = clip_result.get("confidence", 0)
    report.resnet_class = resnet_result.get("predicted_class", "")
    report.resnet_confidence = resnet_result.get("confidence", 0)

    # 投票策略：优先 ResNet，其次 CLIP，最后低置信度 fallback
    if report.resnet_confidence > 0.5:
        # ResNet 置信度足够高，以 ResNet 为主
        report.defect_class = report.resnet_class
        report.defect_class_idx = resnet_result.get("predicted_class_idx", -1)
        report.classification_confidence = report.resnet_confidence
        report.classification_method = "resnet_primary"
    elif report.clip_confidence > 0.3:
        # ResNet 不够自信，但 CLIP 还行，用 CLIP 作为备选
        report.defect_class = report.clip_class
        report.defect_class_idx = clip_result.get("predicted_class_idx", -1)
        report.classification_confidence = report.clip_confidence
        report.classification_method = "clip_fallback"
    else:
        # 两者都不自信，取较高的并标记
        report.defect_class = report.resnet_class or report.clip_class
        report.classification_confidence = max(report.resnet_confidence, report.clip_confidence)
        report.classification_method = "low_confidence"

    # ── Skill 3: 严重程度评估结果 ──
    report.severity = severity_result.get("severity", "")
    report.risk_level = severity_result.get("risk_level", "")
    report.area_ratio = severity_result.get("area_ratio", 0)
    report.bbox_count = severity_result.get("bbox_count", 0)
    report.recommendation = severity_result.get("recommendation", "")

    # ── Skill 4: 校准结果 ──
    report.calibration_applied = calibration_result.get("applied", False)
    report.calibrated_confidence = calibration_result.get("calibrated_confidence", report.classification_confidence)
    report.calibration_notes = calibration_result.get("notes", "")

    # ── Gate 验证结果 ──
    report.gate1_passed = gate1_result.get("passed", False)
    report.gate2_passed = gate2_result.get("passed", False)

    # ── 不确定性标记 ──
    # 收集所有需要人工关注的异常情况
    flags = []
    if report.classification_confidence < 0.6:
        flags.append("low_classification_confidence")  # 分类置信度低
    if report.clip_class != report.resnet_class:
        flags.append("model_disagreement")              # CLIP 和 ResNet 预测不一致
    if not report.gate1_passed:
        flags.append("gate1_failed")                    # 预处理质量不达标
    if not report.gate2_passed:
        flags.append("gate2_failed")                    # 分类准确率不达标
    if report.severity == "severe":
        flags.append("severe_defect")                   # 严重缺陷，需重点关注
    report.uncertainty_flags = flags

    # ── 总体状态判断 ──
    if report.gate2_passed and report.classification_confidence > 0.8:
        report.overall_status = "completed_high_confidence"   # 高置信度完成
    elif report.classification_confidence > 0.5:
        report.overall_status = "completed_medium_confidence" # 中等置信度
    else:
        report.overall_status = "needs_review"                # 需要人工复核

    return report
