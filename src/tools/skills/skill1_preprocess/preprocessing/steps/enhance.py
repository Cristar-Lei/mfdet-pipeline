"""Step 3: 预处理增强
功能：
- CLAHE 自适应直方图均衡（仅处理亮度通道，保护色彩）
- 可选降噪（中值滤波 / 高斯滤波）
- 可选锐化（Unsharp Mask）

原理：
- 转 YCrCb 色彩空间，仅对 Y（亮度）通道操作
- CLAHE 在分块上做直方图均衡，避免全局过曝
- 降噪和锐化也在亮度通道上执行
- 最终转回 RGB 输出
"""

import cv2
import numpy as np
from ..models import ImageData, EnhanceParams


def enhance(image_data: ImageData, params: EnhanceParams = None) -> ImageData:
    """图像增强主函数

    Args:
        image_data: 上一步输出的 ImageData
        params: 增强参数（为 None 或 enabled=False 时跳过）

    Returns:
        增强后的 ImageData
    """
    # 未启用增强时直接返回
    if params is None or not params.enabled:
        return image_data

    arr = image_data.array.copy()

    # ── 色彩空间转换：RGB → YCrCb ──
    # YCrCb 的 Y 通道 = 亮度，Cr/Cb = 色度
    # 只增强亮度可以避免色彩失真
    ycrcb = cv2.cvtColor(arr, cv2.COLOR_RGB2YCrCb)
    y_channel = ycrcb[:, :, 0]  # 提取 Y 通道

    # ── CLAHE 自适应直方图均衡 ──
    # clipLimit: 对比度限制，值越大对比度越强
    # tileGridSize: 分块大小，越小越局部化
    clahe = cv2.createCLAHE(
        clipLimit=params.clip_limit,
        tileGridSize=(params.tile_size, params.tile_size),
    )
    y_channel = clahe.apply(y_channel)

    # ── 降噪 ──
    # 使用位或确保核大小为奇数（OpenCV 要求）
    k = params.denoise_kernel | 1
    if params.denoise_method == "median":
        # 中值滤波：对椒盐噪声效果好
        y_channel = cv2.medianBlur(y_channel, k)
    elif params.denoise_method == "gaussian":
        # 高斯滤波：对高斯噪声效果好
        y_channel = cv2.GaussianBlur(y_channel, (k, k), 0)

    # ── 可选锐化（Unsharp Mask）──
    # 原理：原图 + α * (原图 - 模糊图) = 锐化图
    if params.sharpen_amount > 0:
        blurred = cv2.GaussianBlur(y_channel, (0, 0), 3)
        y_channel = cv2.addWeighted(
            y_channel, 1.0 + params.sharpen_amount,
            blurred, -params.sharpen_amount,
            0,
        )

    # ── 合并回 YCrCb → 转回 RGB ──
    ycrcb[:, :, 0] = y_channel
    result_arr = cv2.cvtColor(ycrcb, cv2.COLOR_YCrCb2RGB)

    return ImageData(
        raw_bytes=image_data.raw_bytes,
        array=result_arr,
        format=image_data.format,
        width=result_arr.shape[1],
        height=result_arr.shape[0],
        channels=result_arr.shape[2],
        dpi=image_data.dpi,
    )
