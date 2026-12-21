"""完整 Pipeline 编排器
流程：Gateway → Skill 1(预处理) → Gate 1 → Skill 2(分类) → Gate 2 → Skill 3(严重程度) → Skill 4(校准) → Skill 5(聚合)
职责：串联所有 Skill，处理异常，记录耗时
"""

import time
import json
import logging
from typing import Dict, Optional
from pathlib import Path

# ─── 导入各 Skill 模块 ───
from .gateway import GatewayInput, process_input as gw_process
from .skill1_preprocess.preprocessing.pipeline import preprocess as s1_preprocess
from .skill2_classify import classify as s2_classify
from .skill3_severity import assess as s3_assess
from .skill4_calibration import calibrate as s4_calibrate
from .skill5_aggregation import aggregate as s5_aggregate, FinalReport

logger = logging.getLogger(__name__)


def run_pipeline(
    image_bytes: bytes,
    filename: str = "unknown",
    source: str = "local",
    metadata: Optional[Dict] = None,
    classify_method: str = "resnet",
) -> Dict:
    """完整 pipeline 主入口：对单张图像执行 5 个 Skill + 2 个 Gate

    Args:
        image_bytes: 图像原始字节数据
        filename: 文件名（用于报告）
        source: 数据来源标识（local / web_upload / api_base64）
        metadata: 额外元数据（预留 Gateway 接口）
        classify_method: 分类模型选择（"resnet" / "clip" / "both"）

    Returns:
        包含最终报告 + 每步中间结果的 dict
    """
    t0 = time.time()  # 记录 pipeline 总耗时起点

    # ═══════════════════════════════════════════
    # Step 0: Gateway 数据接入
    # 验证图像格式、解析元数据、提取基本属性
    # ═══════════════════════════════════════════
    gw_input = GatewayInput(
        image_bytes=image_bytes,
        filename=filename,
        source=source,
        metadata=metadata or {},
    )
    gw_output = gw_process(gw_input)
    gw_dict = {
        "valid": gw_output.valid,
        "error": gw_output.error,
        "filename": gw_output.filename,
        "source": gw_output.source,
        "width": gw_output.width,
        "height": gw_output.height,
        "channels": gw_output.channels,
        "format": gw_output.format,
        "file_size_kb": round(gw_output.file_size_kb, 2),
    }

    # Gateway 验证失败则直接返回，不继续执行
    if not gw_output.valid:
        return {
            "filename": filename,
            "overall_status": "gateway_failed",
            "error": gw_output.error,
            "pipeline_time_ms": round((time.time() - t0) * 1000, 2),
            "steps": {"gateway": gw_dict},
        }

    steps = {"gateway": gw_dict}

    # ═══════════════════════════════════════════
    # Step 1: Skill 1 图像预处理
    # 解码 → 裁切 → 增强(CLAHE) → 归一化(DPI+尺寸)
    # ═══════════════════════════════════════════
    try:
        s1_result = s1_preprocess(
            image_bytes,
            metadata={"filename": filename, "source": source},
        )
        s1_dict = {
            "status": s1_result.status.value,
            "original_size": list(s1_result.original_size),
            "processed_size": list(s1_result.processed_size),
            "dpi": s1_result.dpi,
            "processing_time_ms": round(s1_result.processing_time_ms, 2),
            "errors": s1_result.errors,
        }
        steps["skill1_preprocess"] = s1_dict
        # 将预处理后的 numpy array 转回 bytes，供后续 Skill 使用
        processed_bytes = _array_to_bytes(s1_result.image) if s1_result.image is not None else image_bytes
    except Exception as e:
        # 预处理失败时降级使用原始图像
        s1_dict = {"status": "failed", "error": str(e)}
        steps["skill1_preprocess"] = s1_dict
        processed_bytes = image_bytes

    # ═══════════════════════════════════════════
    # Gate 1: 预处理质量验证
    # 单张模式下通过状态字段判断（批量模式可计算 PSNR/SSIM）
    # ═══════════════════════════════════════════
    gate1 = {"passed": s1_dict.get("status") in ("success", "partial"), "method": "status_check"}
    steps["gate1"] = gate1

    # ═══════════════════════════════════════════
    # Step 2: Skill 2 缺陷分类
    # 支持 ResNet-50 微调（高精度）和 CLIP 零样本（快速）
    # ═══════════════════════════════════════════
    try:
        s2_result = s2_classify(processed_bytes, method=classify_method)
        # 处理 "both" 模式返回的双模型结果
        if isinstance(s2_result, dict) and "clip" in s2_result:
            s2_dict = s2_result  # {"clip": {...}, "resnet": {...}}
        elif isinstance(s2_result, dict):
            s2_dict = {"resnet": s2_result}  # 单模型结果包装为统一格式
        else:
            s2_dict = {"resnet": {"error": "unexpected"}}
        steps["skill2_classify"] = s2_dict
    except Exception as e:
        s2_dict = {"resnet": {"error": str(e), "predicted_class": "unknown", "confidence": 0}}
        steps["skill2_classify"] = s2_dict

    # ═══════════════════════════════════════════
    # Gate 2: 分类准确率验证
    # 置信度 > 0.5 视为通过（实际生产中应使用批量验证）
    # ═══════════════════════════════════════════
    main_classify = s2_dict.get("resnet", s2_dict.get("clip", {}))
    main_conf = main_classify.get("confidence", 0)
    gate2 = {"passed": main_conf > 0.5, "confidence": main_conf, "threshold": 0.5}
    steps["gate2"] = gate2

    # ═══════════════════════════════════════════
    # Step 3: Skill 3 严重程度评估
    # 规则引擎：基于 bbox 面积占比 + 缺陷类型查表
    # ═══════════════════════════════════════════
    try:
        defect_class = main_classify.get("predicted_class", "unknown")
        proc_size = s1_dict.get("processed_size", [200, 200])
        # 默认 bbox 为全图（无精确标注时）
        bboxes = main_classify.get("bboxes", [[0, 0, proc_size[0], proc_size[1]]])
        s3_result = s3_assess(
            defect_class=defect_class,
            bboxes=bboxes,
            image_width=proc_size[0],
            image_height=proc_size[1],
        )
        steps["skill3_severity"] = s3_result
    except Exception as e:
        s3_result = {"severity": "unknown", "risk_level": "unknown", "error": str(e)}
        steps["skill3_severity"] = s3_result

    # ═══════════════════════════════════════════
    # Step 4: Skill 4 自适应校准
    # 温度缩放 + 类别先验修正，提高置信度可靠性
    # ═══════════════════════════════════════════
    try:
        class_probs = main_classify.get("all_probs", {})
        s4_result = s4_calibrate(
            class_probs=class_probs,
            predicted_class=main_classify.get("predicted_class", ""),
            confidence=main_conf,
        )
        steps["skill4_calibration"] = s4_result
    except Exception as e:
        s4_result = {"applied": False, "calibrated_confidence": main_conf, "notes": str(e)}
        steps["skill4_calibration"] = s4_result

    # ═══════════════════════════════════════════
    # Step 5: Skill 5 结果聚合
    # 多模型投票 + 不确定性标记 + 最终报告生成
    # ═══════════════════════════════════════════
    try:
        report = s5_aggregate(
            filename=filename,
            gateway_output=gw_dict,
            preprocess_result=s1_dict,
            classify_result=s2_dict,
            severity_result=s3_result,
            calibration_result=s4_result,
            gate1_result=gate1,
            gate2_result=gate2,
        )
    except Exception as e:
        # Fallback: build a minimal FinalReport from available intermediate data
        report = FinalReport(filename=filename)
        report.source = gw_dict.get("source", "")
        report.image_width = gw_dict.get("width", 0)
        report.image_height = gw_dict.get("height", 0)
        report.file_size_kb = gw_dict.get("file_size_kb", 0)
        report.preprocess_status = s1_dict.get("status", "failed")
        report.processed_size = s1_dict.get("processed_size", [])
        report.preprocess_time_ms = s1_dict.get("processing_time_ms", 0)
        _main_cls = s2_dict.get("resnet", s2_dict.get("clip", {}))
        report.defect_class = _main_cls.get("predicted_class", "unknown")
        report.classification_confidence = _main_cls.get("confidence", 0)
        report.classification_method = "fallback"
        report.clip_class = s2_dict.get("clip", {}).get("predicted_class", "")
        report.clip_confidence = s2_dict.get("clip", {}).get("confidence", 0)
        report.resnet_class = s2_dict.get("resnet", {}).get("predicted_class", "")
        report.resnet_confidence = s2_dict.get("resnet", {}).get("confidence", 0)
        report.severity = s3_result.get("severity", "unknown")
        report.risk_level = s3_result.get("risk_level", "unknown")
        report.area_ratio = s3_result.get("area_ratio", 0)
        report.bbox_count = s3_result.get("bbox_count", 0)
        report.recommendation = s3_result.get("recommendation", "")
        report.calibration_applied = s4_result.get("applied", False)
        report.calibrated_confidence = s4_result.get("calibrated_confidence", _main_cls.get("confidence", 0))
        report.calibration_notes = s4_result.get("notes", "")
        report.gate1_passed = gate1.get("passed", False)
        report.gate2_passed = gate2.get("passed", False)
        report.overall_status = "needs_review"
        report.uncertainty_flags = ["aggregation_fallback", str(e)]
        steps["skill5_aggregation_error"] = str(e)

    # 计算总耗时，组装最终结果
    report.pipeline_time_ms = round((time.time() - t0) * 1000, 2)
    result = report.to_dict()
    result["steps"] = steps  # 保留每步中间结果，便于调试

    # 将原图和处理后图像编码为 base64 PNG，用于前端预览对比
    import base64
    import cv2 as _cv2
    # 原图 base64
    result["original_image_base64"] = base64.b64encode(image_bytes).decode()
    # 处理后图像 base64
    try:
        if 's1_result' in dir() and hasattr(s1_result, 'image') and s1_result.image is not None:
            _bgr = _cv2.cvtColor(s1_result.image, _cv2.COLOR_RGB2BGR)
            _, _buf = _cv2.imencode('.png', _bgr)
            result["processed_image_base64"] = base64.b64encode(_buf.tobytes()).decode()
        else:
            result["processed_image_base64"] = result["original_image_base64"]
    except Exception:
        result["processed_image_base64"] = result["original_image_base64"]

    return result


def _array_to_bytes(arr) -> bytes:
    """将 numpy RGB 图像数组编码为 PNG 格式的 bytes

    用于将 Skill 1 预处理结果传递给后续 Skill。
    """
    import cv2
    import numpy as np
    if isinstance(arr, np.ndarray):
        # OpenCV 使用 BGR 色彩空间，需要转换
        bgr = cv2.cvtColor(arr, cv2.COLOR_RGB2BGR)
        _, buf = cv2.imencode('.png', bgr)
        return buf.tobytes()
    return b""
