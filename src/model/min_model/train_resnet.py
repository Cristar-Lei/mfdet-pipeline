"""ResNet-50 微调训练脚本

功能：
- 在钢表面缺陷数据集上微调 ResNet-50（ImageNet 预训练权重）
- 6 类缺陷分类：crazing, inclusion, patches, pitted_surface, scratches, rolled-in_scale
- 数据增强：水平/垂直翻转、随机旋转、色彩抖动
- 训练策略：Adam 优化器 + StepLR 学习率衰减
- 自动保存最佳模型 checkpoint

使用方式：
    python -m src.model.min_model.train_resnet
"""

import argparse
import json
import random
import torch
import torch.nn as nn
from torch.utils.data import Dataset, DataLoader
from torchvision import transforms, models
from PIL import Image
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[3]
MIN_MODEL_DATA_DIR = PROJECT_ROOT / "src" / "model" / "min_model" / "data"
DEFAULT_TRAIN_MANIFEST = "src/model/min_model/data/manifest/train.json"
DEFAULT_VAL_MANIFEST = "src/model/min_model/data/manifest/val.json"
DEFAULT_TEST_MANIFEST = "src/model/min_model/data/manifest/test.json"
DEFAULT_CHECKPOINT = "src/model/min_model/data/checkpoints/resnet50_best.pth"
DEFAULT_HISTORY = "src/model/min_model/data/checkpoints/train_history.json"


def resolve_model_path(value: str | Path) -> Path:
    """Resolve project-relative model paths and legacy ``data/`` references."""
    path = Path(value)
    if path.is_absolute():
        return path
    candidate = PROJECT_ROOT / path
    normalized = path.as_posix()
    if not candidate.exists() and normalized.startswith("data/"):
        mapped = MIN_MODEL_DATA_DIR / normalized[len("data/"):]
        if mapped.exists():
            return mapped
    return candidate


# ─── 缺陷类别定义 ───
DEFECT_CLASSES = [
    "crazing", "inclusion", "patches",
    "pitted_surface", "scratches", "rolled-in_scale",
]
CLASS_TO_IDX = {c: i for i, c in enumerate(DEFECT_CLASSES)}


class DefectDataset(Dataset):
    """钢表面缺陷 PyTorch Dataset

    从 manifest JSON 文件加载数据，每条记录包含：
    - image_path: 预处理后图像路径
    - primary_class_idx: 缺陷类别索引（0~5）
    - filename: 文件名
    """

    def __init__(self, manifest_path, transform=None):
        """初始化 Dataset

        Args:
            manifest_path: manifest JSON 文件路径（如 src/model/min_model/data/manifest/train.json）
            transform: 图像预处理/增强 transform
        """
        manifest = resolve_model_path(manifest_path)
        with manifest.open(encoding="utf-8") as f:
            self.data = json.load(f)
        self.transform = transform

    def __len__(self):
        return len(self.data)

    def __getitem__(self, idx):
        item = self.data[idx]
        # 加载图像并转为 RGB（处理灰度图）
        image_path = resolve_model_path(item["image_path"])
        img = Image.open(image_path).convert("RGB")
        if self.transform:
            img = self.transform(img)
        label = item["primary_class_idx"]
        return img, label, item["filename"]


def train(
    epochs=50,
    batch_size=32,
    lr=1e-3,
    train_manifest=DEFAULT_TRAIN_MANIFEST,
    val_manifest=DEFAULT_VAL_MANIFEST,
    checkpoint_path=DEFAULT_CHECKPOINT,
    history_path=DEFAULT_HISTORY,
    pretrained=True,
    seed=42,
    progress_callback=None,
):
    """ResNet-50 微调训练主函数

    Args:
        epochs: 训练轮数（默认 50）
        batch_size: 批大小（默认 32）
        lr: 初始学习率（默认 0.001）

    Returns:
        best_acc: 验证集最佳准确率
    """
    random.seed(seed)
    torch.manual_seed(seed)
    if torch.cuda.is_available():
        torch.cuda.manual_seed_all(seed)

    checkpoint_file = resolve_model_path(checkpoint_path)
    history_file = resolve_model_path(history_path)

    device = "cuda" if torch.cuda.is_available() else "cpu"
    print(f"Training on {device}")

    # ── 数据增强 transform ──
    # 训练集：含增强操作，提升泛化能力
    train_transform = transforms.Compose([
        transforms.Resize((224, 224)),          # 统一尺寸（ResNet 输入要求）
        transforms.RandomHorizontalFlip(),       # 水平翻转（50% 概率）
        transforms.RandomVerticalFlip(),         # 垂直翻转（缺陷无方向性）
        transforms.RandomRotation(15),           # 随机旋转 ±15°
        transforms.ColorJitter(brightness=0.2, contrast=0.2),  # 色彩抖动
        transforms.ToTensor(),                   # PIL → Tensor [0,1]
        transforms.Normalize(                    # ImageNet 标准化
            [0.485, 0.456, 0.406], [0.229, 0.224, 0.225]
        ),
    ])
    # 验证集：不做增强，仅标准化
    val_transform = transforms.Compose([
        transforms.Resize((224, 224)),
        transforms.ToTensor(),
        transforms.Normalize([0.485, 0.456, 0.406], [0.229, 0.224, 0.225]),
    ])

    # ── 加载数据集 ──
    train_ds = DefectDataset(train_manifest, train_transform)
    val_ds = DefectDataset(val_manifest, val_transform)
    # num_workers=0 避免多进程在某些环境下的兼容性问题
    train_dl = DataLoader(train_ds, batch_size=batch_size, shuffle=True, num_workers=0)
    val_dl = DataLoader(val_ds, batch_size=batch_size, shuffle=False, num_workers=0)

    # ── 构建模型 ──
    # 使用 ImageNet 预训练权重做迁移学习
    if pretrained:
        try:
            model = models.resnet50(weights=models.ResNet50_Weights.DEFAULT)
        except Exception as exc:
            print(f"Unable to load pretrained weights ({exc}); using random initialization")
            model = models.resnet50(weights=None)
    else:
        model = models.resnet50(weights=None)
    # 替换最后的全连接层：2048 → 6 类（加 Dropout 防过拟合）
    model.fc = nn.Sequential(nn.Dropout(0.5), nn.Linear(model.fc.in_features, 6))
    model.to(device)

    # ── 优化器 & 调度器 ──
    optimizer = torch.optim.Adam(model.parameters(), lr=lr)
    # 每 15 个 epoch 学习率减半
    scheduler = torch.optim.lr_scheduler.StepLR(optimizer, step_size=15, gamma=0.5)
    criterion = nn.CrossEntropyLoss()

    best_acc = 0
    history = []

    # ── 训练循环 ──
    for epoch in range(1, epochs + 1):
        # === 训练阶段 ===
        model.train()
        correct, total, total_loss = 0, 0, 0
        for imgs, labels, _ in train_dl:
            imgs, labels = imgs.to(device), labels.to(device)
            optimizer.zero_grad()                # 清除梯度
            out = model(imgs)                    # 前向传播
            loss = criterion(out, labels)        # 计算损失
            loss.backward()                      # 反向传播
            optimizer.step()                     # 更新参数
            # 统计准确率和损失
            correct += (out.argmax(1) == labels).sum().item()
            total += labels.size(0)
            total_loss += loss.item() * labels.size(0)
        train_acc = correct / total
        train_loss = total_loss / total

        # === 验证阶段（不计算梯度，节省内存）===
        model.eval()
        correct, total = 0, 0
        with torch.no_grad():
            for imgs, labels, _ in val_dl:
                imgs, labels = imgs.to(device), labels.to(device)
                out = model(imgs)
                correct += (out.argmax(1) == labels).sum().item()
                total += labels.size(0)
        val_acc = correct / total

        # 更新学习率
        scheduler.step()

        # 记录训练历史
        history.append({"epoch": epoch, "train_acc": train_acc, "val_acc": val_acc, "train_loss": train_loss})
        if progress_callback:
            progress_callback({
                "epoch": epoch,
                "epochs": epochs,
                "train_acc": train_acc,
                "val_acc": val_acc,
                "train_loss": train_loss,
                "best_acc": max(best_acc, val_acc),
            })

        # 打印进度（首尾 + 每 10 epoch + 新最佳时）
        if epoch % 10 == 0 or epoch == 1 or val_acc > best_acc:
            print(f"Epoch {epoch}/{epochs}  train_acc={train_acc:.4f}  val_acc={val_acc:.4f}  loss={train_loss:.4f}")

        # 保存最佳模型
        if val_acc > best_acc:
            best_acc = val_acc
            checkpoint_file.parent.mkdir(parents=True, exist_ok=True)
            torch.save(model.state_dict(), checkpoint_file)

    # 保存训练历史（用于可视化）
    history_file.parent.mkdir(parents=True, exist_ok=True)
    with history_file.open("w", encoding="utf-8") as f:
        json.dump(history, f, indent=2)

    print(f"Best val accuracy: {best_acc:.4f}")
    return best_acc


def main():
    parser = argparse.ArgumentParser(description="Fine-tune ResNet-50 for magnetic particle inspection")
    parser.add_argument("--epochs", type=int, default=50)
    parser.add_argument("--batch-size", type=int, default=32)
    parser.add_argument("--lr", type=float, default=1e-3)
    parser.add_argument("--train-manifest", default=DEFAULT_TRAIN_MANIFEST)
    parser.add_argument("--val-manifest", default=DEFAULT_VAL_MANIFEST)
    parser.add_argument("--checkpoint", default=DEFAULT_CHECKPOINT)
    parser.add_argument("--history", default=DEFAULT_HISTORY)
    parser.add_argument("--no-pretrained", action="store_true")
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()
    train(
        epochs=args.epochs,
        batch_size=args.batch_size,
        lr=args.lr,
        train_manifest=args.train_manifest,
        val_manifest=args.val_manifest,
        checkpoint_path=args.checkpoint,
        history_path=args.history,
        pretrained=not args.no_pretrained,
        seed=args.seed,
    )


if __name__ == "__main__":
    main()
