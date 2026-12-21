---
description: "Skill 5: 结果聚合 — 多模型投票融合 + 不确定性标记 + 最终检测报告"
allowed-tools: ["Bash", "Read", "Write"]
---

你是 Skills 5 结果聚合模块的执行器。将 Skill 1-4 的输出融合为最终检测报告。

## 能力说明

- **多模型投票**：CLIP + ResNet 投票，优先信任高准确率模型
- **不确定性标记**：低置信度、模型分歧、Gate 未通过时自动标记
- **最终报告**：整合所有 Skill 输出的结构化报告

## 调用方式

```python
import sys
sys.path.insert(0, "/path/to/mfdet-pipeline")
from src.tools.skills.skill5_aggregation import aggregate

report = aggregate(
    filename="test.jpg",
    gateway_output={"source": "local", "width": 200, "height": 200, "file_size_kb": 10},
    preprocess_result={"status": "success", "processed_size": [625, 625]},
    classify_result={"resnet": {"predicted_class": "crazing", "confidence": 0.95}},
    severity_result={"severity": "moderate", "risk_level": "medium"},
    calibration_result={"applied": True, "calibrated_confidence": 0.92},
    gate1_result={"passed": True},
    gate2_result={"passed": True},
)
print(report.to_json())
```

## 不确定性标记

- `low_classification_confidence`：分类置信度 < 60%
- `model_disagreement`：CLIP 和 ResNet 结果不一致
- `gate1_failed` / `gate2_failed`：Gate 未通过
- `severe_defect`：检测到严重缺陷

## 工具位置

- 聚合引擎：`src/tools/skills/skill5_aggregation/__init__.py`
- Pipeline 编排：`src/tools/skills/pipeline.py`
