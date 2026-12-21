"""Skills 包入口

提供完整的磁粉检测 Skills Pipeline：
- Gateway → Skill 1(预处理) → Gate 1 → Skill 2(分类) → Gate 2
  → Skill 3(严重程度) → Skill 4(校准) → Skill 5(聚合)

对外接口：run_pipeline(image_bytes, filename, ...) → Dict
"""
from .pipeline import run_pipeline

__all__ = ["run_pipeline"]
