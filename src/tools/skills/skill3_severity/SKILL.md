---
description: "Skill 3: 严重程度评估 — 规则引擎 + VLM (BLIP-2)，输出风险等级和处置建议"
allowed-tools: ["Bash", "Read", "Write"]
---

你是 Skills 3 严重程度评估模块的执行器。根据缺陷分类结果和图像内容评估严重程度。

## 调用方式

```python
import sys
sys.path.insert(0, "/path/to/mfdet-pipeline")
from src.tools.skills.skill3_severity import assess

result = assess(
    defect_class="crazing",
    bboxes=[[0, 0, 200, 200]],
    image_width=200, image_height=200,
)
```

## 输出格式

```json
{
  "defect_class": "crazing",
  "area_ratio": 0.9572,
  "severity": "severe",
  "risk_level": "high",
  "recommendation": "立即停机，紧急处理",
  "bbox_count": 1,
  "method": "rule_based"
}
```

## 严重程度规则

| 缺陷类型 | 轻微阈值 | 中度阈值 | 基础风险 |
|---------|---------|---------|---------|
| crazing | <15% | 15-35% | medium |
| inclusion | <10% | 10-30% | high |
| patches | <20% | 20-45% | low |
| pitted_surface | <10% | 10-30% | high |
| scratches | <15% | 15-40% | medium |
| rolled-in_scale | <20% | 20-40% | medium |

## 工具位置

- 评估引擎：`src/tools/skills/skill3_severity/__init__.py`
