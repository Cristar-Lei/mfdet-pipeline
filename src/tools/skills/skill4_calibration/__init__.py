"""Skill 4: 自适应校准 (2.6)

功能：
- 温度缩放 (Temperature Scaling)：修正模型过度自信/不自信的问题
- 类别先验修正：贝叶斯方法，后验 ∝ 似然 × 先验
- 不确定性标记：置信度过低时标记，提示人工复核

原理：
- 温度缩放：将 logits 除以温度 T 后再 softmax
  - T > 1：分布更平滑（降低置信度，适合过度自信的模型）
  - T < 1：分布更尖锐（提高置信度）
- 先验修正：乘以类别先验概率后重新归一化，平衡各类别预测倾向
"""

from typing import Dict, Optional
import math


# ─── 全局参数 ───

# 温度参数（从验证集学习得到，默认值 1.5 使分布适度平滑）
DEFAULT_TEMPERATURE = 1.5

# 类别先验概率（从训练集统计，当前为均匀分布 6 类各 1/6）
# 如果训练集分布不均，应修改为实际比例
CLASS_PRIOR = {
    "crazing": 1/6,
    "inclusion": 1/6,
    "patches": 1/6,
    "pitted_surface": 1/6,
    "scratches": 1/6,
    "rolled-in_scale": 1/6,
}

# 不确定性阈值
LOW_CONFIDENCE_THRESHOLD = 0.6       # 低于此值标记为"不确定"
VERY_LOW_CONFIDENCE_THRESHOLD = 0.3  # 低于此值标记为"非常不确定"


def _temperature_scale(probs: Dict[str, float], temperature: float) -> Dict[str, float]:
    """温度缩放：对概率分布做 log → 除以 T → softmax 变换

    原理：
    1. 将概率转回 logit：log(p)
    2. 除以温度 T：log(p) / T
    3. 重新 softmax 得到校准后的概率

    Args:
        probs: 原始类别概率 dict
        temperature: 温度参数（>1 平滑，<1 尖锐）

    Returns:
        校准后的类别概率 dict
    """
    # Step 1 & 2: 概率 → logit → 除以温度
    scaled = {}
    for cls, p in probs.items():
        # 防止 log(0)，用 1e-10 下界
        logit = math.log(max(p, 1e-10)) / temperature
        scaled[cls] = logit

    # Step 3: Re-softmax（数值稳定版本：减去 max 再 exp）
    max_logit = max(scaled.values())
    exp_sum = sum(math.exp(v - max_logit) for v in scaled.values())
    return {cls: math.exp(v - max_logit) / exp_sum for cls, v in scaled.items()}


def _apply_class_prior(probs: Dict[str, float]) -> Dict[str, float]:
    """贝叶斯修正：后验概率 ∝ 似然 × 先验

    原理：P(class|image) ∝ P(image|class) × P(class)
    其中 P(image|class) 用模型输出概率近似，P(class) 用训练集统计

    Args:
        probs: 温度缩放后的类别概率

    Returns:
        先验修正后的类别概率
    """
    # 每个类别概率乘以对应先验
    adjusted = {}
    for cls, p in probs.items():
        prior = CLASS_PRIOR.get(cls, 1/6)
        adjusted[cls] = p * prior

    # 归一化使概率和为 1
    total = sum(adjusted.values())
    if total > 0:
        adjusted = {cls: v / total for cls, v in adjusted.items()}
    return adjusted


def calibrate(
    class_probs: Dict[str, float],
    predicted_class: str,
    confidence: float,
    temperature: Optional[float] = None,
) -> Dict:
    """自适应校准主入口

    Args:
        class_probs: 各类别概率 dict（来自 Skill 2 分类结果）
        predicted_class: 预测类别名称
        confidence: 原始置信度
        temperature: 温度参数（None 时使用默认值）

    Returns:
        校准结果 dict：
        - applied: 是否执行了校准
        - original_confidence: 校准前置信度
        - calibrated_confidence: 校准后置信度
        - uncertain/very_uncertain: 不确定性标记
    """
    T = temperature or DEFAULT_TEMPERATURE
    notes = []

    # 输入校验：无概率数据时跳过校准
    if not class_probs or not predicted_class:
        return {
            "applied": False,
            "original_confidence": confidence,
            "calibrated_confidence": confidence,
            "temperature": T,
            "uncertain": confidence < LOW_CONFIDENCE_THRESHOLD,
            "notes": "No class probs to calibrate",
        }

    # Step 1: 温度缩放（修正模型校准偏差）
    scaled = _temperature_scale(class_probs, T)
    new_conf = scaled.get(predicted_class, confidence)
    notes.append(f"Temperature scaling (T={T})")

    # Step 2: 类别先验修正（平衡各类别预测概率）
    final = _apply_class_prior(scaled)
    calibrated_conf = final.get(predicted_class, new_conf)
    notes.append("Class prior correction")

    # Step 3: 不确定性判断
    uncertain = calibrated_conf < LOW_CONFIDENCE_THRESHOLD
    very_uncertain = calibrated_conf < VERY_LOW_CONFIDENCE_THRESHOLD

    if very_uncertain:
        notes.append("WARNING: Very low confidence, manual review recommended")
    elif uncertain:
        notes.append("Low confidence, consider secondary verification")

    return {
        "applied": True,
        "original_confidence": round(confidence, 4),
        "calibrated_confidence": round(calibrated_conf, 4),
        "temperature": T,
        "uncertain": uncertain,
        "very_uncertain": very_uncertain,
        "calibrated_probs": {k: round(v, 4) for k, v in final.items()},
        "notes": "; ".join(notes),
    }
