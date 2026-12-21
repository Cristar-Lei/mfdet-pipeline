"""Skill 1 预处理模块

提供单张和批量图像预处理接口：
- preprocess(image_bytes, params, metadata) → PreprocessResult
- preprocess_batch(input_dir, output_dir, ...) → List[PreprocessResult]

流水线：解码 → 裁切 → CLAHE增强 → DPI归一化
"""
from .pipeline import preprocess, preprocess_batch

__all__ = ["preprocess", "preprocess_batch"]
