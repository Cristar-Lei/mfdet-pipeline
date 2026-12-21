"""Skill 1 Pipeline 编排器
串联 Step 1(解码) → Step 2(裁切) → Step 3(增强) → Step 4(归一化)

支持两种模式：
- preprocess(): 单张处理
- preprocess_batch(): 批量并发处理（ThreadPoolExecutor + 内存缓冲控制）
"""

import time
import logging
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import List, Optional

import numpy as np

from .models import (
    CropRegion, EnhanceParams, ImageData, ImageMetadata,
    PreprocessParams, PreprocessResult, ProcessingStatus,
)
from .config import DEFAULT_PARAMS
from .steps import decode, crop, enhance, normalize

logger = logging.getLogger(__name__)


def _build_params(params_dict: Optional[dict] = None) -> PreprocessParams:
    """从 dict 构建 PreprocessParams 对象

    Gateway 未来接入时，传入的 dict 参数会在这里转换为类型安全的对象。
    当前使用 config.py 中的 DEFAULT_PARAMS。
    """
    d = DEFAULT_PARAMS.copy()
    if params_dict:
        d.update(params_dict)

    # 构建增强参数
    enhance_raw = d.get("enhance", {})
    if isinstance(enhance_raw, EnhanceParams):
        ep = enhance_raw
    else:
        ep = EnhanceParams(**enhance_raw) if isinstance(enhance_raw, dict) else EnhanceParams()

    # 构建裁切参数
    crop_raw = d.get("crop_region", {})
    cr = CropRegion(**crop_raw) if isinstance(crop_raw, dict) else CropRegion()

    return PreprocessParams(
        dpi=d.get("dpi", 300),
        target_dpi=d.get("target_dpi", 300),
        crop_region=cr,
        enhance=ep,
        max_dimension=d.get("max_dimension", 4096),
    )


def preprocess(
    image_data: bytes,
    params: Optional[dict] = None,
    metadata: Optional[dict] = None,
) -> PreprocessResult:
    """单张图像预处理主入口

    Args:
        image_data: 图像原始字节
        params: 预处理参数 dict（覆盖默认值，Gateway 未来传入）
        metadata: 图像元数据 dict（filename, source 等）

    Returns:
        PreprocessResult，包含处理后的图像数组和状态信息
    """
    preprocess_params = _build_params(params)
    meta = ImageMetadata(**(metadata or {}))

    errors = []
    start = time.time()

    # Step 1: 解码（失败则直接返回 FAILED）
    try:
        img = decode(image_data)
        original_size = (img.width, img.height)
    except Exception as e:
        elapsed = (time.time() - start) * 1000
        return PreprocessResult(
            image=np.zeros((1, 1, 3), dtype=np.uint8),
            original_size=(0, 0),
            processed_size=(0, 0),
            dpi=0,
            processing_time_ms=elapsed,
            filename=meta.filename,
            status=ProcessingStatus.FAILED,
            errors=[f"decode failed: {e}"],
            metadata=meta,
        )

    # Step 2: 裁切（失败时记录错误继续，不中断 pipeline）
    try:
        img = crop(img, preprocess_params.crop_region)
    except Exception as e:
        errors.append(f"crop skipped: {e}")

    # Step 3: 增强（失败时记录错误继续）
    try:
        img = enhance(img, preprocess_params.enhance)
    except Exception as e:
        errors.append(f"enhance skipped: {e}")

    # Step 4: 归一化（失败时记录错误继续）
    try:
        img = normalize(img, preprocess_params)
    except Exception as e:
        errors.append(f"normalize skipped: {e}")

    # 计算耗时，确定状态
    elapsed = (time.time() - start) * 1000
    status = ProcessingStatus.PARTIAL if errors else ProcessingStatus.SUCCESS

    return PreprocessResult(
        image=img.array,
        original_size=original_size,
        processed_size=(img.width, img.height),
        dpi=img.dpi,
        processing_time_ms=elapsed,
        filename=meta.filename,
        status=status,
        errors=errors,
        metadata=meta,
    )


def _process_one_file(
    file_path: Path,
    params: Optional[dict] = None,
) -> PreprocessResult:
    """处理单个文件（供线程池调用的内部函数）"""
    try:
        raw = file_path.read_bytes()
        metadata = {"filename": file_path.name, "source": "local_dataset"}
        return preprocess(raw, params=params, metadata=metadata)
    except Exception as e:
        return PreprocessResult(
            image=np.zeros((1, 1, 3), dtype=np.uint8),
            original_size=(0, 0),
            processed_size=(0, 0),
            dpi=0,
            processing_time_ms=0,
            filename=file_path.name,
            status=ProcessingStatus.FAILED,
            errors=[str(e)],
        )


def preprocess_batch(
    input_dir: str,
    output_dir: Optional[str] = None,
    params: Optional[dict] = None,
    max_workers: int = 4,
    extensions: tuple = (".jpg", ".jpeg", ".png", ".tiff", ".bmp"),
) -> List[PreprocessResult]:
    """批量并发预处理

    Args:
        input_dir: 输入图像目录
        output_dir: 输出目录（None 时结果保留在内存）
        params: 预处理参数
        max_workers: 并发线程数
        extensions: 支持的文件扩展名

    Returns:
        所有图像的 PreprocessResult 列表

    内存控制策略：
    - 按文件粒度提交到线程池，避免一次性加载所有文件
    - output_dir 不为 None 时，处理完立即写入磁盘并释放 numpy 数组
    """
    input_path = Path(input_dir)
    files = sorted(
        p for p in input_path.iterdir()
        if p.suffix.lower() in extensions
    )

    if not files:
        logger.warning("No image files found in %s", input_dir)
        return []

    if output_dir:
        Path(output_dir).mkdir(parents=True, exist_ok=True)

    results: List[PreprocessResult] = []
    total = len(files)
    success_count = 0

    logger.info("Processing %d images with %d workers ...", total, max_workers)

    # 使用线程池并发处理
    with ThreadPoolExecutor(max_workers=max_workers) as executor:
        # 提交所有任务
        future_map = {
            executor.submit(_process_one_file, f, params): f
            for f in files
        }

        # 按完成顺序收集结果
        for i, future in enumerate(as_completed(future_map), 1):
            file_path = future_map[future]
            try:
                result = future.result()
            except Exception as e:
                result = PreprocessResult(
                    image=np.zeros((1, 1, 3), dtype=np.uint8),
                    original_size=(0, 0),
                    processed_size=(0, 0),
                    dpi=0,
                    processing_time_ms=0,
                    filename=file_path.name,
                    status=ProcessingStatus.FAILED,
                    errors=[str(e)],
                )

            # 写入磁盘并释放内存（防止大量图像同时驻留 RAM）
            if output_dir and result.status != ProcessingStatus.FAILED:
                import cv2
                out_path = Path(output_dir) / f"{file_path.stem}_processed.png"
                cv2.imwrite(
                    str(out_path),
                    cv2.cvtColor(result.image, cv2.COLOR_RGB2BGR),
                )
                result.image = np.zeros((1, 1, 3), dtype=np.uint8)  # 释放大数组

            results.append(result)
            if result.status == ProcessingStatus.SUCCESS:
                success_count += 1

            # 每 100 张打印进度
            if i % 100 == 0 or i == total:
                logger.info("Progress: %d/%d (%d success)", i, total, success_count)

    # 打印汇总
    failed = sum(1 for r in results if r.status == ProcessingStatus.FAILED)
    partial = sum(1 for r in results if r.status == ProcessingStatus.PARTIAL)
    logger.info(
        "Done. Total=%d Success=%d Partial=%d Failed=%d",
        total, success_count, partial, failed,
    )
    return results
