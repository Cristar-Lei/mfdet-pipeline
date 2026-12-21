"""Step 4: 输出归一化
功能：
- DPI 归一化：将图像 resize 到目标 DPI（默认 300）
- 尺寸约束：限制最大边长（默认 4096px），防止后续模型内存溢出
- 数据类型标准化：确保输出为 uint8 RGB

resize 插值选择：
- DPI 放大时用 INTER_LANCZOS4（高质量）
- 尺寸缩小用 INTER_AREA（防锯齿）
"""

import cv2
import numpy as np
from ..models import ImageData, PreprocessParams


def normalize(image_data: ImageData, params: PreprocessParams) -> ImageData:
    """输出归一化主函数

    Args:
        image_data: 上一步输出的 ImageData
        params: 归一化参数（target_dpi, max_dimension）

    Returns:
        归一化后的 ImageData
    """
    arr = image_data.array.copy()

    # ── DPI 归一化 ──
    # 例：原图 72dpi → 目标 300dpi = 放大 4.17 倍
    if image_data.dpi != params.target_dpi and image_data.dpi > 0:
        scale = params.target_dpi / image_data.dpi
        new_w = max(1, int(arr.shape[1] * scale))
        new_h = max(1, int(arr.shape[0] * scale))
        # LANCZOS4：高质量插值，适合放大
        arr = cv2.resize(arr, (new_w, new_h), interpolation=cv2.INTER_LANCZOS4)

    # ── 尺寸约束 ──
    # 限制最大边长，防止过大图像导致后续模型 OOM
    h, w = arr.shape[:2]
    if max(w, h) > params.max_dimension:
        scale = params.max_dimension / max(w, h)
        new_w = max(1, int(w * scale))
        new_h = max(1, int(h * scale))
        # AREA：面积插值，适合缩小（抗锯齿）
        arr = cv2.resize(arr, (new_w, new_h), interpolation=cv2.INTER_AREA)

    # ── 数据类型标准化 ──
    # 确保输出为 uint8（OpenCV 和后续模型的期望格式）
    if arr.dtype != np.uint8:
        arr = np.clip(arr, 0, 255).astype(np.uint8)

    return ImageData(
        raw_bytes=image_data.raw_bytes,
        array=arr,
        format=image_data.format,
        width=arr.shape[1],
        height=arr.shape[0],
        channels=arr.shape[2],
        dpi=params.target_dpi,
    )
