#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
ROOT_DIR="$(cd "${SCRIPT_DIR}/../.." && pwd)"
WHEEL_DIR="${ROOT_DIR}/wheels"
mkdir -p "${WHEEL_DIR}"

file_size() {
    stat -c%s "$1" 2>/dev/null || stat -f%z "$1"
}

download() {
    local name="$1"
    local url="$2"
    local min_bytes="$3"
    local destination="${WHEEL_DIR}/${name}"

    if [ -f "${destination}" ] && [ "$(file_size "${destination}")" -ge "${min_bytes}" ]; then
        echo "Already downloaded: ${name}"
        return
    fi

    echo "Downloading ${name} ..."
    curl -L --fail --retry 10 --retry-delay 3 --connect-timeout 30 \
        -C - -o "${destination}" "${url}"
}

download \
    "torch-2.6.0+cpu-cp311-cp311-linux_x86_64.whl" \
    "https://mirrors.aliyun.com/pytorch-wheels/cpu/torch-2.6.0%2Bcpu-cp311-cp311-linux_x86_64.whl" \
    160000000

download \
    "torchvision-0.21.0+cpu-cp311-cp311-linux_x86_64.whl" \
    "https://mirrors.aliyun.com/pytorch-wheels/cpu/torchvision-0.21.0%2Bcpu-cp311-cp311-linux_x86_64.whl" \
    1000000

echo "PyTorch wheels are ready in ${WHEEL_DIR}"
