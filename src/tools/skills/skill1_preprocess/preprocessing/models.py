"""Skill 1 数据模型定义
定义预处理 pipeline 中所有步骤间传递的数据结构
"""

from dataclasses import dataclass, field
from enum import Enum
from typing import Optional
import numpy as np


# ─── 枚举类型 ───

class ImageFormat(Enum):
    """支持的图像格式"""
    JPEG = "jpeg"
    PNG = "png"
    TIFF = "tiff"
    BMP = "bmp"
    UNKNOWN = "unknown"


class ProcessingStatus(Enum):
    """处理状态（允许 PARTIAL：部分步骤失败但未完全中断）"""
    SUCCESS = "success"    # 全部步骤成功
    FAILED = "failed"      # 解码失败，pipeline 中断
    PARTIAL = "partial"    # 后续步骤有失败但未中断


# ─── 参数配置 ───

@dataclass
class CropRegion:
    """裁切区域参数（来自 Gateway 的 crop_config）
    当前阶段默认不裁切（全图），Gateway 接入后可指定区域
    """
    x: int = 0              # 裁切起始 x 坐标
    y: int = 0              # 裁切起始 y 坐标
    width: Optional[int] = None   # 裁切宽度（None = 原图宽度）
    height: Optional[int] = None  # 裁切高度（None = 原图高度）


@dataclass
class EnhanceParams:
    """图像增强参数
    控制 CLAHE 对比度增强和降噪的行为
    """
    enabled: bool = True           # 是否启用增强
    clip_limit: float = 2.0       # CLAHE 对比度限制（越大对比度越强）
    tile_size: int = 8            # CLAHE 分块大小（8x8 像素）
    denoise_method: str = "median"  # 降噪方法：median（中值）| gaussian（高斯）
    denoise_kernel: int = 3       # 降噪核大小（必须为奇数）
    sharpen_amount: float = 0.0   # 锐化强度 0-1（0 = 不锐化）


@dataclass
class PreprocessParams:
    """预处理总参数（来自 Gateway 的 dpi_config + crop_config）"""
    dpi: int = 300                              # 原始 DPI
    target_dpi: int = 300                       # 目标 DPI（归一化用）
    crop_region: CropRegion = field(default_factory=CropRegion)
    enhance: EnhanceParams = field(default_factory=EnhanceParams)
    max_dimension: int = 4096                   # 最大边长限制


# ─── 数据结构 ───

@dataclass
class ImageMetadata:
    """图像元数据（来自 Gateway，当前用占位值）"""
    source: str = "unknown"       # 数据来源
    timestamp: str = ""           # 时间戳
    page_index: int = 0           # 页码（多页文档用）
    filename: str = ""            # 文件名


@dataclass
class ImageData:
    """中间数据结构：各步骤间传递的图像数据

    Pipeline 中 Step1-4 之间通过此结构传递，每步接收 ImageData 并返回新的 ImageData
    """
    raw_bytes: bytes                           # 原始字节（不变）
    array: Optional[np.ndarray] = None         # 图像数组 (H, W, C) uint8
    format: ImageFormat = ImageFormat.UNKNOWN  # 图像格式
    width: int = 0                             # 图像宽度
    height: int = 0                            # 图像高度
    channels: int = 0                          # 通道数（RGB=3）
    dpi: int = 300                             # 当前 DPI


@dataclass
class PreprocessResult:
    """Skill 1 最终输出：预处理结果

    传给 pipeline 编排器，再由编排器分发给后续 Skill
    """
    image: np.ndarray                           # 处理后的图像数组
    original_size: tuple                        # 原始尺寸 (w, h)
    processed_size: tuple                       # 处理后尺寸 (w, h)
    dpi: int                                    # 最终 DPI
    processing_time_ms: float                   # 总耗时
    filename: str = ""                          # 文件名
    status: ProcessingStatus = ProcessingStatus.SUCCESS  # 处理状态
    errors: list = field(default_factory=list)  # 错误信息列表
    metadata: ImageMetadata = field(default_factory=ImageMetadata)  # 元数据
