"""Gateway 数据接入层 (技术方案 2.1)
接收外部图像数据 → 验证格式 → 解析元数据 → 输出标准化数据给 Skill 1

支持的数据来源：
- 本地文件路径读取
- Web 上传（前端表单）
- Base64 编码（API 接口）
- 未来：飞书 webhook / 其他平台推送
"""

import io
import json
import base64
from dataclasses import dataclass, field
from typing import Optional, Dict, Any
from pathlib import Path
from PIL import Image


@dataclass
class GatewayInput:
    """Gateway 接收的原始输入数据

    Attributes:
        image_bytes: 图像原始字节
        filename: 原始文件名
        source: 数据来源标识（local_file / web_upload / api_base64）
        metadata: 扩展元数据字典（预留飞书等平台的额外信息）
    """
    image_bytes: bytes
    filename: str = "unknown"
    source: str = "local_upload"
    metadata: Dict[str, Any] = field(default_factory=dict)

    @staticmethod
    def from_file(file_path: str) -> "GatewayInput":
        """从本地文件路径创建输入"""
        path = Path(file_path)
        return GatewayInput(
            image_bytes=path.read_bytes(),
            filename=path.name,
            source="local_file",
        )

    @staticmethod
    def from_upload(filename: str, file_bytes: bytes) -> "GatewayInput":
        """从前端上传创建输入"""
        return GatewayInput(
            image_bytes=file_bytes,
            filename=filename,
            source="web_upload",
        )

    @staticmethod
    def from_base64(filename: str, b64_str: str) -> "GatewayInput":
        """从 Base64 字符串创建输入（API 接口用）"""
        return GatewayInput(
            image_bytes=base64.b64decode(b64_str),
            filename=filename,
            source="api_base64",
        )


@dataclass
class GatewayOutput:
    """Gateway 处理后的标准化输出，传给 Skill 1

    Attributes:
        image_bytes: 验证后的图像字节（已转 RGB）
        filename: 文件名
        source: 数据来源
        width/height/channels: 图像尺寸和通道数
        format: 图像格式（JPEG/PNG 等）
        file_size_kb: 文件大小（KB）
        valid: 是否通过验证
        error: 验证失败时的错误信息
    """
    image_bytes: bytes
    filename: str
    source: str
    width: int
    height: int
    channels: int
    format: str
    file_size_kb: float
    metadata: Dict[str, Any] = field(default_factory=dict)
    valid: bool = True
    error: Optional[str] = None


def process_input(gw_input: GatewayInput) -> GatewayOutput:
    """Gateway 处理入口

    流程：PIL 验证图像完整性 → 转 RGB → 提取尺寸/格式 → 输出 GatewayOutput
    验证失败时返回 valid=False 和错误信息，pipeline 会据此中断。
    """
    try:
        # 第一步：验证图像文件完整性
        img = Image.open(io.BytesIO(gw_input.image_bytes))
        img.verify()

        # 第二步：重新打开提取属性（verify 后 PIL 对象不可用）
        img = Image.open(io.BytesIO(gw_input.image_bytes))
        # 统一转为 RGB（处理 RGBA、灰度等格式）
        if img.mode != 'RGB':
            img = img.convert('RGB')

        return GatewayOutput(
            image_bytes=gw_input.image_bytes,
            filename=gw_input.filename,
            source=gw_input.source,
            width=img.width,
            height=img.height,
            channels=3,  # RGB 固定 3 通道
            format=img.format or "UNKNOWN",
            file_size_kb=len(gw_input.image_bytes) / 1024,
            metadata=gw_input.metadata,
        )
    except Exception as e:
        # 验证失败：返回空数据 + 错误信息
        return GatewayOutput(
            image_bytes=b"",
            filename=gw_input.filename,
            source=gw_input.source,
            width=0, height=0, channels=0,
            format="ERROR",
            file_size_kb=0,
            valid=False,
            error=str(e),
        )
