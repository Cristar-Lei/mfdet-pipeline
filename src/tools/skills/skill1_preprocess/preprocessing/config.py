"""Skill 1 预处理默认配置

当前 Gateway 尚未接入外部参数，使用此文件中的默认值。
未来 Gateway 接入后，这些参数会被外部传入的配置覆盖。
"""

DEFAULT_PARAMS = {
    "dpi": 300,
    "target_dpi": 300,
    "crop_region": {"x": 0, "y": 0, "width": None, "height": None},
    "enhance": {
        "enabled": True,
        "clip_limit": 2.0,
        "tile_size": 8,
        "denoise_method": "median",
        "denoise_kernel": 3,
        "sharpen_amount": 0.0,
    },
    "max_dimension": 4096,
}

VALIDATION_RULES = {
    "min_width": 10,
    "min_height": 10,
    "max_file_size_mb": 50,
    "supported_formats": ["jpeg", "png", "tiff", "bmp"],
}
