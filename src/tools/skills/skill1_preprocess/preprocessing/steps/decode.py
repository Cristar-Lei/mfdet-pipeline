"""Step 1: 图像解码
功能：
- 通过 magic bytes 检测图像格式（JPEG/PNG/TIFF/BMP）
- 使用 PIL 解码为统一的 RGB numpy array
- 从 EXIF 信息提取 DPI（不依赖 Gateway 参数）
"""

import io
import numpy as np
from PIL import Image

from ..models import ImageData, ImageFormat

# 文件头 magic bytes → 格式映射表
_MAGIC = {
    b'\xff\xd8\xff': ImageFormat.JPEG,      # JPEG 文件头
    b'\x89PNG\r\n\x1a\n': ImageFormat.PNG,   # PNG 文件头
    b'II*\x00': ImageFormat.TIFF,            # TIFF (Intel 字节序)
    b'MM\x00*': ImageFormat.TIFF,            # TIFF (Motorola 字节序)
    b'BM': ImageFormat.BMP,                  # BMP 文件头
}


def detect_format(raw_bytes: bytes) -> ImageFormat:
    """通过文件头 magic bytes 判断图像格式

    Args:
        raw_bytes: 图像原始字节

    Returns:
        ImageFormat 枚举值，无法识别时返回 UNKNOWN
    """
    for magic, fmt in _MAGIC.items():
        if raw_bytes[:len(magic)] == magic:
            return fmt
    return ImageFormat.UNKNOWN


def decode(raw_bytes: bytes) -> ImageData:
    """将原始字节解码为标准化的 ImageData

    流程：格式检测 → PIL 解码 → 统一 RGB → 提取 DPI → 输出 numpy array

    Args:
        raw_bytes: 图像原始字节数据

    Returns:
        ImageData，包含 numpy array、格式、尺寸、DPI 等信息
    """
    # 1. 检测格式
    fmt = detect_format(raw_bytes)

    # 2. PIL 解码
    img = Image.open(io.BytesIO(raw_bytes))

    # 3. 统一转为 RGB（处理 RGBA、L 灰度、P 调色板等模式）
    if img.mode != 'RGB':
        img = img.convert('RGB')

    # 4. 转为 numpy array (H, W, C)，dtype=uint8
    array = np.array(img, dtype=np.uint8)

    # 5. 从 EXIF 提取 DPI（默认 300）
    dpi = img.info.get('dpi', (300, 300))
    dpi_val = int(dpi[0]) if isinstance(dpi, tuple) else int(dpi)

    return ImageData(
        raw_bytes=raw_bytes,
        array=array,
        format=fmt,
        width=array.shape[1],    # numpy shape: (H, W, C) → width=shape[1]
        height=array.shape[0],   # height=shape[0]
        channels=array.shape[2], # channels=shape[2]
        dpi=dpi_val,
    )
