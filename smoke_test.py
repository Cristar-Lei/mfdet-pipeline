#!/usr/bin/env python3
"""安装完成后的最小烟雾测试。"""

from pathlib import Path
import os
import sys


PROJECT_ROOT = Path(__file__).resolve().parent


def main() -> int:
    os.chdir(PROJECT_ROOT)
    sys.path.insert(0, str(PROJECT_ROOT))

    from src.paths import CHECKPOINTS_DIR, ORIGIN_DIR

    print("[1/3] 检查 Python 依赖...")
    try:
        import cv2
        import flask
        import numpy
        import PIL
        import torch
        import torchvision
    except ImportError as exc:
        print(f"依赖缺失: {exc}")
        print("请先执行: python -m pip install -r requirements.txt")
        return 1

    print(
        f"  Python {sys.version.split()[0]}, "
        f"PyTorch {torch.__version__}, "
        f"TorchVision {torchvision.__version__}"
    )
    print(
        f"  OpenCV {cv2.__version__}, Pillow {PIL.__version__}, "
        f"NumPy {numpy.__version__}, Flask {flask.__version__}"
    )

    checkpoint = CHECKPOINTS_DIR / "resnet50_best.pth"
    sample = ORIGIN_DIR / "crazing_1.jpg"
    if not checkpoint.is_file():
        print(f"[2/3] 模型文件不存在: {checkpoint}")
        return 1
    if not sample.is_file():
        print(f"[2/3] 示例图片不存在: {sample}")
        return 1
    print(f"[2/3] 模型和示例图片存在（{checkpoint.stat().st_size / 1024 / 1024:.1f} MB）")

    print("[3/3] 运行 ResNet-50 推理...")
    from src.tools.skills.pipeline import run_pipeline

    result = run_pipeline(
        image_bytes=sample.read_bytes(),
        filename=sample.name,
        source="smoke_test",
        classify_method="resnet",
    )
    if result.get("overall_status") == "gateway_failed":
        print(f"Gateway 验证失败: {result.get('error')}")
        return 1

    skill2 = result.get("steps", {}).get("skill2_classify", {})
    resnet = skill2.get("resnet", skill2)
    if not isinstance(resnet, dict) or resnet.get("error"):
        print(f"模型推理失败: {resnet}")
        return 1

    print(
        "  预测类别: "
        f"{resnet.get('predicted_class')}，"
        f"置信度: {float(resnet.get('confidence', 0)) * 100:.1f}%"
    )
    print("SMOKE TEST PASSED")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
