#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
ROOT_DIR="$(cd "${SCRIPT_DIR}/../.." && pwd)"
cd "$ROOT_DIR"

if ! command -v docker >/dev/null 2>&1; then
    echo "ERROR: 未找到 Docker，请先安装 Docker。"
    exit 1
fi

if ! docker info >/dev/null 2>&1; then
    echo "ERROR: Docker 守护进程未运行。"
    exit 1
fi

echo "正在构建并启动磁痕检验台..."
if ! docker compose up -d --build; then
    echo "构建失败。如为 Docker Hub 或软件源网络错误，请查看 README 的网络受限说明。"
    exit 1
fi

PORT="${MFDET_PORT:-5000}"
echo ""
echo "磁痕检验台已启动：http://127.0.0.1:${PORT}"
echo "容器名称：mfdet-inspection-workbench"
docker compose ps
