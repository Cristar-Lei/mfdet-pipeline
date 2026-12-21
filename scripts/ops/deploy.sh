#!/usr/bin/env bash
# 磁粉检测 Skills Pipeline - Linux 一键部署脚本
# 用法: bash scripts/ops/deploy.sh [--gpu --torch-index-url URL] [--with-clip]

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
ROOT_DIR="$(cd "${SCRIPT_DIR}/../.." && pwd)"
cd "$ROOT_DIR"

FORCE_GPU=false
INSTALL_CLIP=false
TORCH_INDEX_URL="${TORCH_INDEX_URL:-}"

while [ "$#" -gt 0 ]; do
    case "$1" in
        --gpu)
            FORCE_GPU=true
            shift
            ;;
        --torch-index-url)
            if [ "$#" -lt 2 ]; then
                echo "ERROR: --torch-index-url 缺少 URL"
                exit 1
            fi
            TORCH_INDEX_URL="$2"
            shift 2
            ;;
        --with-clip)
            INSTALL_CLIP=true
            shift
            ;;
        --skip-clip)
            INSTALL_CLIP=false
            shift
            ;;
        *)
            echo "未知参数: $1"
            echo "用法: bash scripts/ops/deploy.sh [--gpu --torch-index-url URL] [--with-clip]"
            exit 1
            ;;
    esac
done

echo "========================================"
echo "  磁粉检测 Skills Pipeline 部署"
echo "========================================"

echo "[1/6] 检查 Python 环境..."
BOOTSTRAP_PYTHON="${PYTHON:-python3}"
if ! command -v "$BOOTSTRAP_PYTHON" >/dev/null 2>&1; then
    BOOTSTRAP_PYTHON=python
fi
if ! command -v "$BOOTSTRAP_PYTHON" >/dev/null 2>&1; then
    echo "ERROR: 未找到 Python，请先安装 Python 3.10+"
    exit 1
fi

PY_VERSION="$("$BOOTSTRAP_PYTHON" -c 'import sys; print(f"{sys.version_info.major}.{sys.version_info.minor}")')"
PY_MAJOR="$("$BOOTSTRAP_PYTHON" -c 'import sys; print(sys.version_info.major)')"
PY_MINOR="$("$BOOTSTRAP_PYTHON" -c 'import sys; print(sys.version_info.minor)')"
if [ "$PY_MAJOR" -lt 3 ] || { [ "$PY_MAJOR" -eq 3 ] && [ "$PY_MINOR" -lt 10 ]; }; then
    echo "ERROR: 需要 Python 3.10+，当前版本: $PY_VERSION"
    exit 1
fi
echo "  Python $PY_VERSION OK"

echo "[2/6] 检查硬件..."
if command -v nvidia-smi >/dev/null 2>&1 && nvidia-smi >/dev/null 2>&1; then
    echo "  检测到 NVIDIA GPU；如需 GPU 推理，请使用 --gpu 并指定 PyTorch 索引地址"
else
    echo "  未检测到 NVIDIA GPU，使用 CPU"
fi

echo "[3/6] 配置虚拟环境..."
VENV_DIR="$ROOT_DIR/.venv"
if [ ! -d "$VENV_DIR" ]; then
    "$BOOTSTRAP_PYTHON" -m venv "$VENV_DIR"
fi
PYTHON="$VENV_DIR/bin/python"
"$PYTHON" -m pip install --upgrade pip

echo "[4/6] 安装 PyTorch..."
if [ "$FORCE_GPU" = true ]; then
    if [ -z "$TORCH_INDEX_URL" ]; then
        echo "ERROR: --gpu 需要同时提供 --torch-index-url"
        echo "请到 https://pytorch.org/get-started/locally/ 获取适用于当前 CUDA 的地址"
        exit 1
    fi
else
    TORCH_INDEX_URL="${TORCH_INDEX_URL:-https://download.pytorch.org/whl/cpu}"
fi
"$PYTHON" -m pip install torch torchvision --index-url "$TORCH_INDEX_URL"

echo "[5/6] 安装项目依赖..."
"$PYTHON" -m pip install -r requirements.txt
if [ "$INSTALL_CLIP" = true ]; then
    echo "  安装可选 CLIP..."
    "$PYTHON" -m pip install git+https://github.com/openai/CLIP.git
fi

if [ ! -f "src/frontend/dist/index.html" ]; then
    if command -v npm >/dev/null 2>&1; then
        echo "  构建 Vue 3 前端..."
        (
            cd src/frontend
            npm install --no-audit --no-fund
            npm run build
        )
    else
        echo "  WARNING: 未找到 npm，Vue 前端尚未构建"
        echo "  推荐改用: bash scripts/ops/start-docker.sh"
    fi
fi

echo "[6/6] 运行烟雾测试..."
"$PYTHON" smoke_test.py

echo ""
echo "========================================"
echo "  部署完成"
echo "========================================"
echo "启动 Web:"
echo "  cd \"$ROOT_DIR\""
echo "  source .venv/bin/activate"
echo "  python start_web.py"
echo "访问地址: http://127.0.0.1:5000"
