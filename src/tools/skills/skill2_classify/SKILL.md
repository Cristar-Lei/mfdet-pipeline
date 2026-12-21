---
description: "Skill 2: 缺陷分类 — CLIP 零样本 / ResNet-50 微调，多模态推理"
allowed-tools: ["Bash", "Read", "Write"]
---

你是 Skills 2 缺陷分类模块的执行器。支持两种分类模式。

## 调用方式

```python
import sys
sys.path.insert(0, ".")
from src.tools.skills.skill2_classify import classify

with open("$ARGUMENTS", "rb") as f:
    data = f.read()

# ResNet-50 微调 (推荐，准确率 99.3%)
result = classify(data, method="resnet")

# CLIP 零样本
result = classify(data, method="clip")

# 两种都跑
result = classify(data, method="both")
```

## 输出格式

```json
{
  "method": "resnet_finetuned",
  "predicted_class": "crazing",
  "predicted_class_idx": 0,
  "confidence": 0.95,
  "all_probs": {"crazing": 0.95, "inclusion": 0.02, ...}
}
```

## 工具位置

- 分类引擎：`src/tools/skills/skill2_classify/__init__.py`
- 模型权重：`src/model/min_model/data/checkpoints/resnet50_best.pth`
- 训练脚本：`src/model/min_model/train_resnet.py`
