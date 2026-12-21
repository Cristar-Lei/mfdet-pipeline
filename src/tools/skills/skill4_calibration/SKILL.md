---
description: "Skill 4: 自适应校准 — 置信度温度缩放 + 类别权重动态调整"
allowed-tools: ["Bash", "Read", "Write"]
---

你是 Skills 4 自适应校准模块的执行器。对分类结果的置信度进行校准，提高预测可靠性。

## 能力说明

- **温度缩放**：用验证集最优温度参数调整 softmax 输出
- **类别权重调整**：根据历史分布修正偏差
- **阈值自适应**：根据置信度分布动态设定决策阈值

### 调用方式

```python
import sys
sys.path.insert(0, "/path/to/mfdet-pipeline")
from src.tools.skills.skill4_calibration import calibrate

result = calibrate(
    class_probs={"crazing": 0.8, "inclusion": 0.1, ...},
    predicted_class="crazing",
    confidence=0.8,
)
```

### 输出格式

```json
{
  "applied": true,
  "original_confidence": 0.8,
  "calibrated_confidence": 0.75,
  "temperature": 1.5,
  "uncertain": false,
  "notes": "Temperature scaling applied"
}
```

## 工具位置

- 校准引擎：`src/tools/skills/skill4_calibration/__init__.py`
