---
description: "Skill 1: 图像预处理 — 解码/裁切/增强/归一化，OpenCV pipeline"
allowed-tools: ["Bash", "Read", "Write", "Glob"]
---

你是 Skills 1 图像预处理模块的执行器。本 Skill 提供磁粉检测图像的预处理流水线。

## Pipeline 步骤

1. **图像解码**：格式检测(JPEG/PNG/TIFF) → 统一 RGB numpy array
2. **预处理裁切**：按 Gateway 的 crop_config 裁切感兴趣区域
3. **预处理增强**：CLAHE 直方图均衡 + 中值降噪 + 可选锐化
4. **输出归一化**：DPI 归一化 + 尺寸约束(最大边4096px)

## 调用方式

```python
import sys
sys.path.insert(0, ".")
from src.tools.skills.skill1_preprocess.preprocessing import preprocess

with open("$ARGUMENTS", "rb") as f:
    result = preprocess(f.read(), metadata={"filename": "$ARGUMENTS"})
print(result.status, result.processed_size, result.processing_time_ms)
```

## 批量处理

```bash
python -c "
from src.tools.skills.skill1_preprocess.preprocessing import preprocess_batch
results = preprocess_batch(
    'src/model/min_model/data/origin',
    'src/model/min_model/data/processed',
    max_workers=8,
)
"
```

## 工具位置

- Pipeline：`src/tools/skills/skill1_preprocess/preprocessing/pipeline.py`
- 模型：`src/tools/skills/skill1_preprocess/preprocessing/models.py`
- 各步骤：`src/tools/skills/skill1_preprocess/preprocessing/steps/`
