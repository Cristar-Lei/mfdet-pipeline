# 模型数据与权重说明

本目录中的公开清单仍随仓库维护，但以下文件不提交到 Git：

- `origin/`：NEU Surface Defect Database 原始图像
- `Annotation/`：对应 Pascal VOC XML 标注
- `checkpoints/*.pth` 等模型权重

这样做可以避免公开仓库携带体积较大的二进制文件，并避免在未确认第三方数据条款的情况下再次分发数据集。

## 准备训练或完整评估数据

1. 从东北大学官方渠道获取 NEU Surface Defect Database。
2. 将 1800 张 JPEG 图像放入 `src/model/min_model/data/origin/`。
3. 将对应 XML 标注放入 `src/model/min_model/data/Annotation/`。
4. 保持 `manifest/` 中的相对路径不变。

如果只需要快速体验界面，可直接使用：

- 单图：`src/tests/data/crazing_92.jpg`
- 批量示例：`demo_output/input/mfdet-batch-sample.zip`

## 准备模型权重

训练候选模型：

```bash
python -m src.model.min_model.train_resnet
```

也可以从项目 GitHub Releases 下载权重，放到：

```text
src/model/min_model/data/checkpoints/resnet50_best.pth
```

不要将真实权重、个人数据或本地配置提交到 Git。
