"""Skill 2: 缺陷分类 (技术方案 2.4 多模态推理)
支持两种分类模式：
- CLIP ViT-B/32 零样本：无需训练，通过文本 prompt 匹配（准确率 ~27%）
- ResNet-50 微调：在钢表面缺陷数据集上训练（准确率 99.3%）

6 类缺陷：crazing, inclusion, patches, pitted_surface, scratches, rolled-in_scale
"""

import torch
import torch.nn as nn
import json
import io
import threading
from pathlib import Path
from typing import Dict, List, Optional, Tuple
from PIL import Image
from torchvision import transforms, models

# ─── 缺陷类别定义 ───
DEFECT_CLASSES = [
    "crazing",          # 0: 裂纹
    "inclusion",        # 1: 夹杂物
    "patches",          # 2: 表面补丁
    "pitted_surface",   # 3: 点蚀面
    "scratches",        # 4: 划痕
    "rolled-in_scale",  # 5: 轧入氧化皮
]

# CLIP 零样本使用的文本 prompt（描述每类缺陷的视觉特征）
CLASS_PROMPTS = [
    "a photo of steel surface with crazing defects, micro cracks",
    "a photo of steel surface with inclusion defects, foreign particles",
    "a photo of steel surface with patches, surface patches",
    "a photo of steel surface with pitted surface, corrosion pits",
    "a photo of steel surface with scratches, surface scratches",
    "a photo of steel surface with rolled-in scale defects",
]

# ─── 全局模型缓存（懒加载，避免重复加载）──
_clip_model = None        # CLIP 模型
_clip_preprocess = None   # CLIP 预处理 transform
_clip_text_features = None  # CLIP 文本特征（预先计算）
_device = "cuda" if torch.cuda.is_available() else "cpu"

_resnet_model = None      # ResNet-50 微调模型
_resnet_transform = None  # ResNet 预处理 transform
_clip_lock = threading.Lock()
_resnet_lock = threading.Lock()


def reset_model_cache(include_clip: bool = False) -> None:
    """清空已加载模型，使下一次推理重新读取 checkpoint。"""
    global _resnet_model, _resnet_transform
    global _clip_model, _clip_preprocess, _clip_text_features

    with _resnet_lock:
        _resnet_model = None
        _resnet_transform = None

    if include_clip:
        with _clip_lock:
            _clip_model = None
            _clip_preprocess = None
            _clip_text_features = None


# ─── CLIP 模型加载 ───

def _load_clip():
    """懒加载 CLIP ViT-B/32 模型 + 预计算文本特征"""
    global _clip_model, _clip_preprocess, _clip_text_features
    if _clip_model is not None:
        return  # 已加载，跳过

    with _clip_lock:
        if _clip_model is not None:
            return

        import clip
        print(f"[Skill2] Loading CLIP ViT-B/32 on {_device} ...")
        _clip_model, _clip_preprocess = clip.load("ViT-B/32", device=_device)

        # 预计算所有类别的文本特征向量（只需算一次）
        tokens = clip.tokenize(CLASS_PROMPTS).to(_device)
        with torch.no_grad():
            _clip_text_features = _clip_model.encode_text(tokens)
            _clip_text_features /= _clip_text_features.norm(dim=-1, keepdim=True)  # L2 归一化


# ─── ResNet 模型加载 ───

def _load_resnet():
    """懒加载 ResNet-50 微调模型（从 checkpoint 恢复）"""
    global _resnet_model, _resnet_transform
    if _resnet_model is not None:
        return  # 已加载，跳过

    with _resnet_lock:
        if _resnet_model is not None:
            return

        ckpt_path = (
            Path(__file__).resolve().parents[4]
            / "src"
            / "model"
            / "min_model"
            / "data"
            / "checkpoints"
            / "resnet50_best.pth"
        )
        if not ckpt_path.exists():
            print("[Skill2] ResNet checkpoint not found, need training first")
            return

        print(f"[Skill2] Loading ResNet-50 fine-tuned ...")
        # ImageNet 标准化参数
        _resnet_transform = transforms.Compose([
            transforms.Resize((224, 224)),
            transforms.ToTensor(),
            transforms.Normalize([0.485, 0.456, 0.406], [0.229, 0.224, 0.225]),
        ])

        # 构建模型：ResNet-50 backbone + 自定义分类头（Dropout + 6类输出）
        model = models.resnet50(weights=None)
        model.fc = nn.Sequential(
            nn.Dropout(0.5),  # 防过拟合
            nn.Linear(model.fc.in_features, 6),  # 6 类缺陷
        )
        ckpt = torch.load(str(ckpt_path), map_location=_device, weights_only=True)
        model.load_state_dict(ckpt)
        model.to(_device).eval()
        _resnet_model = model


# ─── 分类函数 ───

def classify_clip(image_bytes: bytes) -> Dict:
    """CLIP 零样本分类

    原理：计算图像特征与各类别文本特征的余弦相似度，softmax 得到概率
    优点：无需训练，可解释
    缺点：工业缺陷类间视觉差异小，零样本准确率低
    """
    _load_clip()
    img = Image.open(io.BytesIO(image_bytes)).convert("RGB")
    # CLIP 预处理：resize → center crop → normalize
    img_t = _clip_preprocess(img).unsqueeze(0).to(_device)

    with torch.no_grad():
        feat = _clip_model.encode_image(img_t)
        feat /= feat.norm(dim=-1, keepdim=True)  # L2 归一化
        sims = (feat @ _clip_text_features.T).squeeze(0)  # 余弦相似度
        probs = sims.softmax(dim=-1)  # softmax 转为概率

    idx = probs.argmax().item()
    return {
        "method": "clip_zero_shot",
        "predicted_class": DEFECT_CLASSES[idx],
        "predicted_class_idx": idx,
        "confidence": round(probs[idx].item(), 4),
        "all_probs": {c: round(probs[i].item(), 4) for i, c in enumerate(DEFECT_CLASSES)},
    }


def classify_resnet(image_bytes: bytes) -> Dict:
    """ResNet-50 微调分类

    优点：准确率高（99.3%），推理快
    缺点：需要标注数据训练
    """
    _load_resnet()
    if _resnet_model is None:
        return {"method": "resnet_finetuned", "error": "Model not trained"}

    img = Image.open(io.BytesIO(image_bytes)).convert("RGB")
    img_t = _resnet_transform(img).unsqueeze(0).to(_device)

    with torch.no_grad():
        logits = _resnet_model(img_t)
        probs = torch.softmax(logits, dim=-1)

    idx = probs.argmax(dim=-1).item()
    return {
        "method": "resnet_finetuned",
        "predicted_class": DEFECT_CLASSES[idx],
        "predicted_class_idx": idx,
        "confidence": round(probs[0, idx].item(), 4),
        "all_probs": {c: round(probs[0, i].item(), 4) for i, c in enumerate(DEFECT_CLASSES)},
    }


def classify(image_bytes: bytes, method: str = "resnet") -> Dict:
    """分类主入口

    Args:
        image_bytes: 图像字节数据
        method: 分类方式
            - "resnet": ResNet-50 微调（推荐，默认）
            - "clip": CLIP 零样本
            - "both": 两种都跑，返回 {"clip": {...}, "resnet": {...}}

    Returns:
        分类结果 dict
    """
    if method == "clip":
        return classify_clip(image_bytes)
    elif method == "both":
        # 双模型对比模式
        clip_r = classify_clip(image_bytes)
        resnet_r = classify_resnet(image_bytes)
        return {"clip": clip_r, "resnet": resnet_r}
    else:
        return classify_resnet(image_bytes)
