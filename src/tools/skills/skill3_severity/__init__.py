"""Skill 3: 严重程度评估 (2.5 特征提取)

功能：
- 根据缺陷类型和面积占比评估严重程度
- 两种模式：规则引擎（当前实现）/ VLM 评估（BLIP-2，需 GPU + 网络）
- 输出严重程度（minor/moderate/severe）+ 风险等级（low/medium/high）+ 处置建议

评估逻辑：
1. 计算缺陷 bbox 面积占图像总面积的比例
2. 根据缺陷类型查表获取面积阈值，判断严重程度
3. 综合缺陷类型的固有风险等级，计算最终风险等级
4. 查表获取处置建议
"""

from typing import Dict, List
from pathlib import Path

# ─── 缺陷类型风险配置表 ───
# 每种缺陷类型定义了：
# - base_risk: 固有风险等级（inclusion/pitted_surface 更危险）
# - minor_threshold: 面积占比低于此值 → 轻微
# - severe_threshold: 面积占比高于此值 → 严重
DEFECT_RISK_MAP = {
    "crazing":         {"base_risk": "medium", "minor_threshold": 0.15, "severe_threshold": 0.35},
    "inclusion":       {"base_risk": "high",   "minor_threshold": 0.10, "severe_threshold": 0.30},
    "patches":         {"base_risk": "low",    "minor_threshold": 0.20, "severe_threshold": 0.45},
    "pitted_surface":  {"base_risk": "high",   "minor_threshold": 0.10, "severe_threshold": 0.30},
    "scratches":       {"base_risk": "medium", "minor_threshold": 0.15, "severe_threshold": 0.40},
    "rolled-in_scale": {"base_risk": "medium", "minor_threshold": 0.20, "severe_threshold": 0.40},
}

# ─── 处置建议表 ───
# 按 (严重程度, 风险等级) 组合查表
RISK_RECOMMENDATIONS = {
    ("minor", "low"):    "记录存档，定期复检",
    ("minor", "medium"): "记录存档，缩短复检周期",
    ("minor", "high"):   "密切关注，增加检测频率",
    ("moderate", "low"): "安排计划性检修",
    ("moderate", "medium"): "尽快安排维修，加强监控",
    ("moderate", "high"): "立即安排维修，必要时减压运行",
    ("severe", "low"):   "立即安排维修",
    ("severe", "medium"): "立即停机检修",
    ("severe", "high"):  "紧急停机，紧急处理",
}


def _calc_area_ratio(bboxes: List[List[int]], img_w: int, img_h: int) -> float:
    """计算所有 bbox 的面积占图像总面积的比例

    Args:
        bboxes: 边界框列表，每项为 [x1, y1, x2, y2]
        img_w: 图像宽度
        img_h: 图像高度

    Returns:
        面积占比（0~1）
    """
    # 累加所有 bbox 的面积：(x2-x1) * (y2-y1)
    total = sum(
        (b[2] - b[0]) * (b[3] - b[1])
        for b in bboxes if len(b) == 4
    )
    # 防止除零
    return total / (img_w * img_h) if img_w * img_h > 0 else 0


def _classify_severity(area_ratio: float, defect_class: str) -> str:
    """根据面积占比和缺陷类型判断严重程度

    判断规则：
    - area_ratio >= severe_threshold → "severe"
    - area_ratio >= minor_threshold  → "moderate"
    - 低于 minor_threshold          → "minor"
    """
    # 获取该缺陷类型的阈值配置，未知类型使用默认值
    config = DEFECT_RISK_MAP.get(defect_class, {"minor_threshold": 0.15, "severe_threshold": 0.35})
    if area_ratio >= config["severe_threshold"]:
        return "severe"
    elif area_ratio >= config["minor_threshold"]:
        return "moderate"
    else:
        return "minor"


def assess(
    defect_class: str,
    bboxes: List[List[int]],
    image_width: int,
    image_height: int,
) -> Dict:
    """规则引擎严重程度评估主入口

    Args:
        defect_class: 缺陷类型名称（如 "crazing"）
        bboxes: 缺陷边界框列表 [[x1,y1,x2,y2], ...]
        image_width: 图像宽度（像素）
        image_height: 图像高度（像素）

    Returns:
        评估结果 dict，包含：
        - area_ratio: 缺陷面积占比
        - severity: 严重程度（minor/moderate/severe）
        - risk_level: 综合风险等级（low/medium/high）
        - recommendation: 处置建议
    """
    # Step 1: 计算缺陷面积占比
    area_ratio = _calc_area_ratio(bboxes, image_width, image_height)

    # Step 2: 根据面积占比判断严重程度
    severity = _classify_severity(area_ratio, defect_class)

    # Step 3: 获取缺陷类型的固有风险等级
    base_risk = DEFECT_RISK_MAP.get(defect_class, {"base_risk": "medium"})["base_risk"]

    # Step 4: 综合风险等级 = min(2, 固有风险 + 严重程度)
    # 例如：high(2) + moderate(1) = 3 → clamp 到 2(high)
    #       medium(1) + minor(0) = 1 → medium
    risk_order = {"low": 0, "medium": 1, "high": 2}
    sev_order = {"minor": 0, "moderate": 1, "severe": 2}
    combined = min(2, risk_order.get(base_risk, 1) + sev_order.get(severity, 0))
    risk_levels = ["low", "medium", "high"]
    risk_level = risk_levels[combined]

    # Step 5: 查表获取处置建议
    recommendation = RISK_RECOMMENDATIONS.get(
        (severity, risk_level), "请人工复核"
    )

    return {
        "defect_class": defect_class,
        "area_ratio": round(area_ratio, 4),
        "severity": severity,
        "risk_level": risk_level,
        "bbox_count": len(bboxes),
        "recommendation": recommendation,
        "method": "rule_based",
    }
