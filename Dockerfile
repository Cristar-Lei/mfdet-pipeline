ARG NODE_IMAGE=docker.m.daocloud.io/library/node:22-alpine
ARG PYTHON_IMAGE=docker.m.daocloud.io/library/python:3.11-slim

FROM ${NODE_IMAGE} AS frontend-builder

ARG NPM_REGISTRY=https://registry.npmmirror.com
ENV NODE_OPTIONS=--dns-result-order=ipv4first

WORKDIR /build/frontend

COPY src/frontend/package*.json ./
RUN --mount=type=cache,target=/root/.npm,sharing=locked \
    npm config set registry "${NPM_REGISTRY}" \
    && npm config set fetch-retries 2 \
    && npm config set fetch-timeout 120000 \
    && npm install --no-audit --no-fund --prefer-offline

COPY src/frontend/ ./
RUN npm run build


FROM ${PYTHON_IMAGE} AS runtime

ARG APP_VERSION=latest
ARG PIP_INDEX_URL=https://pypi.tuna.tsinghua.edu.cn/simple
ARG TORCH_INDEX_URL=https://download.pytorch.org/whl/cpu
ARG TORCH_FIND_LINKS=https://mirrors.aliyun.com/pytorch-wheels/cpu/
ARG TORCH_VERSION=2.6.0+cpu
ARG TORCHVISION_VERSION=0.21.0+cpu
ARG APT_MIRROR=http://mirrors.aliyun.com/debian
ARG APT_SECURITY_MIRROR=http://mirrors.aliyun.com/debian-security
LABEL org.opencontainers.image.title="磁痕检验台"
LABEL org.opencontainers.image.description="Magnetic particle inspection workbench with Vue 3 and Flask"
LABEL org.opencontainers.image.version="${APP_VERSION}"

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PIP_INDEX_URL=${PIP_INDEX_URL} \
    WEB_PORT=5000

WORKDIR /app

ENV DEBIAN_FRONTEND=noninteractive

RUN --mount=type=cache,target=/var/cache/apt,sharing=locked \
    --mount=type=cache,target=/var/lib/apt/lists,sharing=locked \
    set -eux; \
    if [ -f /etc/apt/sources.list.d/debian.sources ]; then \
        source_file=/etc/apt/sources.list.d/debian.sources; \
    else \
        source_file=/etc/apt/sources.list; \
    fi; \
    cp "${source_file}" /tmp/debian-sources.original; \
    ok=0; \
    for pair in \
        "${APT_MIRROR}|${APT_SECURITY_MIRROR}" \
        "http://mirrors.aliyun.com/debian|http://mirrors.aliyun.com/debian-security" \
        "http://mirrors.cloud.tencent.com/debian|http://mirrors.cloud.tencent.com/debian-security" \
        "http://mirrors.ustc.edu.cn/debian|http://mirrors.ustc.edu.cn/debian-security" \
        "http://repo.huaweicloud.com/debian|http://repo.huaweicloud.com/debian-security" \
        "http://deb.debian.org/debian|http://deb.debian.org/debian-security"; do \
        mirror="${pair%%|*}"; \
        security="${pair#*|}"; \
        cp /tmp/debian-sources.original "${source_file}"; \
        sed -i \
            -e "s|http://deb.debian.org/debian-security|${security}|g" \
            -e "s|https://deb.debian.org/debian-security|${security}|g" \
            -e "s|http://deb.debian.org/debian|${mirror}|g" \
            -e "s|https://deb.debian.org/debian|${mirror}|g" \
            "${source_file}"; \
        rm -rf /var/lib/apt/lists/*; \
        if apt-get \
            -o Acquire::http::Timeout=15 \
            -o Acquire::https::Timeout=15 \
            -o Acquire::Retries=0 \
            -o Acquire::ForceIPv4=true \
            -o Acquire::Languages=none \
            update \
            && apt-get \
                -o Acquire::http::Timeout=15 \
                -o Acquire::https::Timeout=15 \
                -o Acquire::Retries=0 \
                -o Acquire::ForceIPv4=true \
                install -y --no-install-recommends libgomp1; then \
            ok=1; \
            break; \
        fi; \
    done; \
    test "${ok}" = "1"; \
    apt-get -o Acquire::ForceIPv4=true install -y --no-install-recommends libglib2.0-0t64 \
        || apt-get -o Acquire::ForceIPv4=true install -y --no-install-recommends libglib2.0-0 \
        || true; \
    rm -f /tmp/debian-sources.original

COPY requirements.txt requirements-docker.txt ./

RUN --mount=type=bind,source=wheels,target=/tmp/wheels,readonly \
    --mount=type=cache,target=/root/.cache/pip,sharing=locked \
    if ls /tmp/wheels/torch-*.whl >/dev/null 2>&1 \
        && ls /tmp/wheels/torchvision-*.whl >/dev/null 2>&1; then \
        python -m pip install \
            --default-timeout=120 \
            --retries=3 \
            --index-url "${PIP_INDEX_URL}" \
            --find-links /tmp/wheels \
            "torch==${TORCH_VERSION}" \
            "torchvision==${TORCHVISION_VERSION}"; \
    elif python -m pip install \
            --default-timeout=120 \
            --retries=3 \
            --index-url "${PIP_INDEX_URL}" \
            --find-links "${TORCH_FIND_LINKS}" \
            "torch==${TORCH_VERSION}" \
            "torchvision==${TORCHVISION_VERSION}"; then \
        true; \
    else \
        python -m pip install \
            --default-timeout=120 \
            --retries=3 \
            --index-url "${PIP_INDEX_URL}" \
            --extra-index-url "${TORCH_INDEX_URL}" \
            "torch==${TORCH_VERSION}" \
            "torchvision==${TORCHVISION_VERSION}"; \
    fi

RUN --mount=type=cache,target=/root/.cache/pip,sharing=locked \
    python -m pip install \
        --default-timeout=120 \
        --retries=3 \
        -r requirements-docker.txt

RUN useradd --create-home --uid 10001 --shell /usr/sbin/nologin mfdet \
    && mkdir -p /app/.mfdet/memory /app/.mfdet/cache/images /app/.mfdet/agent \
    && chown -R 10001:10001 /app/.mfdet

COPY --chown=10001:10001 src/__init__.py src/config.py src/paths.py ./src/
COPY --chown=10001:10001 src/server ./src/server
COPY --chown=10001:10001 src/tools ./src/tools
COPY --chown=10001:10001 src/gateway/__init__.py ./src/gateway/
COPY --chown=10001:10001 src/gateway/dingtalk ./src/gateway/dingtalk
COPY --chown=10001:10001 src/model/__init__.py ./src/model/
COPY --chown=10001:10001 src/model/min_model/__init__.py src/model/min_model/train_resnet.py src/model/min_model/evaluate_resnet.py ./src/model/min_model/
# Keep the large model/data layer independent so normal code changes stay cached.
COPY --chown=10001:10001 src/model/min_model/data ./src/model/min_model/data
COPY --chown=10001:10001 doc ./doc
COPY --chown=10001:10001 .mfdet ./.mfdet
COPY --chown=10001:10001 start_web.py start_bot.py smoke_test.py ./
COPY --from=frontend-builder --chown=10001:10001 /build/frontend/dist ./src/frontend/dist

USER mfdet

EXPOSE 5000

HEALTHCHECK --interval=30s --timeout=5s --start-period=25s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:5000/api/health', timeout=3)" || exit 1

CMD ["gunicorn", "--bind", "0.0.0.0:5000", "--workers", "1", "--threads", "8", "--timeout", "600", "--access-logfile", "-", "--error-logfile", "-", "src.server.wsgi:app"]
