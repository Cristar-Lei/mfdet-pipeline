"""Step 2: 预处理裁切
功能：
- 按 CropRegion 参数裁切感兴趣区域
- 当 CropRegion 为全默认值时跳过裁切（当前阶段默认行为）
- 对裁切坐标做边界 clamp 保护，防止越界
"""

import numpy as np
from ..models import ImageData, CropRegion


def crop(image_data: ImageData, region: CropRegion) -> ImageData:
    """按指定区域裁切图像

    Args:
        image_data: 上一步输出的 ImageData
        region: 裁切区域参数（x, y, width, height）

    Returns:
        裁切后的 ImageData（如果 region 为全默认则原样返回）
    """
    # 全默认值 = 不裁切（直接返回原图）
    if region.x == 0 and region.y == 0 and region.width is None and region.height is None:
        return image_data

    arr = image_data.array
    h, w = arr.shape[:2]

    # 坐标 clamp：确保不超出图像边界
    x = max(0, min(region.x, w))
    y = max(0, min(region.y, h))
    # 宽高默认值：剩余空间
    rw = region.width if region.width else w - x
    rh = region.height if region.height else h - y
    # 宽高 clamp：至少 1 像素，不超过剩余空间
    rw = max(1, min(rw, w - x))
    rh = max(1, min(rh, h - y))

    # numpy 数组切片裁切（copy 避免视图引用）
    cropped = arr[y:y + rh, x:x + rw].copy()

    return ImageData(
        raw_bytes=image_data.raw_bytes,
        array=cropped,
        format=image_data.format,
        width=cropped.shape[1],
        height=cropped.shape[0],
        channels=cropped.shape[2],
        dpi=image_data.dpi,
    )
