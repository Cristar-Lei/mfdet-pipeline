"""磁痕检验台 Flask 后端。

功能：
- 提供单张、批量、Base64 与下载 API
- 托管 Vue 3 + Vite 构建产物（src/frontend/dist）
- 可选 LLM 编排器端点由 start_web.py 注册

启动方式：
    cd src/frontend && npm run build
    python start_web.py
"""

import sys
import os

# 将项目根目录加入 sys.path，并切为工作目录
# 这样无论从哪里启动（python app.py / python -m src.server.app）都能正常 import 和读取数据
_project_root = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
sys.path.insert(0, _project_root)
os.chdir(_project_root)

import base64
import io
import json
import random
import shutil
import tempfile
import threading
import time
import zipfile
import tarfile
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor, as_completed
from flask import Flask, request, jsonify, send_file, send_from_directory

from src.paths import FRONTEND_DIST_REL, ORIGIN_REL
from src.tools.agent.service import register_agent_routes
from src.tools.skills.pipeline import run_pipeline

# ── Redis 可选依赖（可用时启用异步队列，不可用时回退到 ThreadPoolExecutor）──
_REDIS_AVAILABLE = False
_redis_client = None
try:
    import redis as _redis_module
    _redis_client = _redis_module.Redis(host='localhost', port=6379, db=0, socket_connect_timeout=2)
    _redis_client.ping()
    _REDIS_AVAILABLE = True
except Exception:
    _REDIS_AVAILABLE = False
    _redis_client = None

# ── Flask 应用配置 ──
app = Flask(__name__)
app.config['MAX_CONTENT_LENGTH'] = 200 * 1024 * 1024  # 限制上传大小 200MB（支持批量）
app.config['MAX_FORM_PARTS'] = 5000  # 支持一次上传数千张图片
_frontend_dist = Path(_project_root) / FRONTEND_DIST_REL

# 批量结果缓存：key=递增ID, value=完整结果列表（含 base64 图片）
_batch_cache = {}
_batch_counter = 0
_batch_lock = threading.Lock()
_batch_cache_root = Path(_project_root) / ".mfdet" / "cache" / "batches"
_batch_cache_ttl_seconds = 3600
_batch_cache_max_sets = 10

# 异步任务缓存：key=递增 task_id, value={status, total, success, failed, results, batch_id, ...}
_task_cache = {}
_task_counter = 0

# 画廊样本缓存（含 TTL 避免每次刷新都重新跑 pipeline）
_gallery_cache = {"timestamp": 0, "json_samples": [], "image_samples": []}
_GALLERY_TTL = 300  # 5 分钟

# 支持的图像扩展名
IMAGE_EXTENSIONS = {'.jpg', '.jpeg', '.png', '.bmp', '.tiff', '.tif'}
# 支持的压缩包扩展名
ARCHIVE_EXTENSIONS = {'.zip', '.tar', '.gz', '.tgz'}


@app.route('/')
def index():
    index_file = _frontend_dist / "index.html"
    if not index_file.is_file():
        return (
            "<!doctype html><html lang='zh-CN'><meta charset='utf-8'>"
            "<title>磁痕检验台 · 前端尚未构建</title>"
            "<body style='font-family:sans-serif;padding:40px;line-height:1.7'>"
            "<h1>磁痕检验台</h1>"
            "<p>Vue 前端尚未构建。请运行 <code>docker compose up -d --build</code>，"
            "或进入 <code>src/frontend/</code> 执行 <code>npm install &amp;&amp; npm run build</code>。</p>"
            "</body></html>",
            503,
            {"Content-Type": "text/html; charset=utf-8"},
        )
    return send_file(index_file, mimetype="text/html", max_age=0)


@app.route('/assets/<path:filename>')
def frontend_assets(filename):
    return send_from_directory(
        _frontend_dist / "assets",
        filename,
        max_age=31536000,
    )


@app.route('/api/health')
def api_health():
    return jsonify({
        "status": "ok",
        "service": "mfdet-inspection-workbench",
        "frontend_built": (_frontend_dist / "index.html").is_file(),
    })


@app.route('/<path:path>')
def frontend_fallback(path):
    if path.startswith("api/"):
        return jsonify({"error": "API endpoint not found"}), 404
    if path == "favicon.svg" and (_frontend_dist / "favicon.svg").is_file():
        return send_from_directory(_frontend_dist, "favicon.svg", max_age=86400)
    index_file = _frontend_dist / "index.html"
    if index_file.is_file():
        return send_file(index_file, mimetype="text/html", max_age=0)
    return index()


def register_orchestrator_routes(orchestrator):
    """为 Flask 应用注册可选 LLM 编排器端点。"""
    if "api_orchestrator" in app.view_functions:
        return

    @app.route("/api/orchestrator", methods=["POST"], endpoint="api_orchestrator")
    def orchestrator_endpoint():
        try:
            file = request.files.get("file")
            message = request.form.get("message", "")
            mode = request.form.get("mode", "auto")
            method = request.form.get("method", "resnet")
            image_bytes = file.read() if file else None
            filename = file.filename if file else "unknown"
            result = orchestrator.process(
                image_bytes=image_bytes,
                filename=filename,
                message=message,
                classify_method=method,
                mode=mode,
            )
            return jsonify(result)
        except Exception as exc:
            return jsonify({"success": False, "error": str(exc)}), 500

    @app.route(
        "/api/orchestrator/status",
        methods=["GET"],
        endpoint="api_orchestrator_status",
    )
    def orchestrator_status():
        return jsonify(orchestrator.get_status())


@app.route('/api/pipeline', methods=['POST'])
def api_pipeline():
    if 'file' not in request.files:
        return jsonify({"error": "No file uploaded"}), 400

    file = request.files['file']
    if file.filename == '':
        return jsonify({"error": "Empty filename"}), 400

    method = request.form.get('method', 'resnet')
    file_bytes = file.read()

    try:
        result = run_pipeline(
            image_bytes=file_bytes,
            filename=file.filename,
            source="web_upload",
            classify_method=method,
        )
    except Exception as e:
        return jsonify({"error": f"Pipeline failed: {e}"}), 500

    return jsonify(result)


@app.route('/api/pipeline/base64', methods=['POST'])
def api_pipeline_base64():
    """API 接口：接收 base64 编码的图像"""
    try:
        data = request.get_json(force=True, silent=True)
    except Exception:
        data = None
    if not data or 'image' not in data:
        return jsonify({"error": "No image data"}), 400

    file_bytes = base64.b64decode(data['image'])
    filename = data.get('filename', 'api_upload.jpg')
    method = data.get('method', 'resnet')

    try:
        result = run_pipeline(
            image_bytes=file_bytes,
            filename=filename,
            source="api_base64",
            classify_method=method,
        )
    except Exception as e:
        return jsonify({"error": f"Pipeline failed: {e}"}), 500

    return jsonify(result)


def _is_image(filename: str) -> bool:
    """判断文件名是否为支持的图像格式"""
    return Path(filename).suffix.lower() in IMAGE_EXTENSIONS


def _is_archive(filename: str) -> bool:
    """判断文件名是否为支持的压缩包格式"""
    return Path(filename).suffix.lower() in ARCHIVE_EXTENSIONS


def _extract_images_from_archive(file_bytes: bytes, filename: str) -> list:
    """从压缩包中提取图像文件，返回 [(filename, bytes), ...] 列表

    安全检查：跳过路径包含 '..' 的条目（防止路径遍历攻击）
    """
    images = []
    suffix = Path(filename).suffix.lower()

    try:
        if suffix == '.zip':
            with zipfile.ZipFile(io.BytesIO(file_bytes)) as zf:
                for info in zf.infolist():
                    if '..' in info.filename or info.is_dir():
                        continue
                    if _is_image(info.filename):
                        data = zf.read(info)
                        name = Path(info.filename).name
                        images.append((name, data))
        elif suffix in ('.tar', '.gz', '.tgz'):
            mode = 'r:gz' if suffix in ('.gz', '.tgz') else 'r:*'
            with tarfile.open(fileobj=io.BytesIO(file_bytes), mode=mode) as tf:
                for member in tf.getmembers():
                    if not member.isfile() or '..' in member.name:
                        continue
                    if _is_image(member.name):
                        data = tf.extractfile(member).read()
                        name = Path(member.name).name
                        images.append((name, data))
    except Exception as e:
        print(f"Archive extraction error ({filename}): {e}")

    return images


def _run_single_pipeline(img_name, img_bytes, method):
    """单张图像 pipeline 执行（供并发调用）"""
    result = run_pipeline(
        image_bytes=img_bytes,
        filename=img_name,
        source="batch_upload",
        classify_method=method,
    )
    return {
        "filename": result.get("filename", img_name),
        "defect_class": result.get("defect_class", ""),
        "calibrated_confidence": result.get("calibrated_confidence", 0),
        "severity": result.get("severity", ""),
        "risk_level": result.get("risk_level", ""),
        "overall_status": result.get("overall_status", ""),
        "pipeline_time_ms": result.get("pipeline_time_ms", 0),
        "original_image_base64": result.get("original_image_base64", ""),
        "processed_image_base64": result.get("processed_image_base64", ""),
        "processed_size": result.get("processed_size", []),
        "original_size": [result.get("image_width", 0), result.get("image_height", 0)],
    }


def _next_batch_id():
    global _batch_counter
    with _batch_lock:
        _batch_counter += 1
        return _batch_counter


def _batch_directory(batch_id):
    return _batch_cache_root / str(batch_id)


def _write_batch_item(batch_id, index, payload):
    batch_dir = _batch_directory(batch_id)
    batch_dir.mkdir(parents=True, exist_ok=True)
    item_path = batch_dir / f"{index}.json"
    with item_path.open("w", encoding="utf-8") as stream:
        json.dump(payload, stream, ensure_ascii=False)


def _write_batch_meta(batch_id, count):
    batch_dir = _batch_directory(batch_id)
    batch_dir.mkdir(parents=True, exist_ok=True)
    meta_path = batch_dir / "meta.json"
    with meta_path.open("w", encoding="utf-8") as stream:
        json.dump({
            "batch_id": batch_id,
            "count": count,
            "created_at": time.time(),
        }, stream, ensure_ascii=False)


def _read_batch_meta(batch_id):
    meta_path = _batch_directory(batch_id) / "meta.json"
    if not meta_path.is_file():
        return None
    try:
        with meta_path.open("r", encoding="utf-8") as stream:
            return json.load(stream)
    except Exception:
        return None


def _read_batch_item(batch_id, index):
    cached = _batch_cache.get(batch_id)
    if cached is not None:
        if index < 0 or index >= len(cached):
            return None
        return cached[index]

    meta = _read_batch_meta(batch_id)
    if not meta or index < 0 or index >= int(meta.get("count", 0)):
        return None
    item_path = _batch_directory(batch_id) / f"{index}.json"
    if not item_path.is_file():
        return None
    try:
        with item_path.open("r", encoding="utf-8") as stream:
            return json.load(stream)
    except Exception:
        return None


def _cleanup_batch_cache(keep_batch_id=None):
    if not _batch_cache_root.is_dir():
        return
    now = time.time()
    directories = []
    for path in _batch_cache_root.iterdir():
        if not path.is_dir() or not path.name.isdigit():
            continue
        batch_id = int(path.name)
        try:
            modified_at = path.stat().st_mtime
        except OSError:
            modified_at = 0
        directories.append((modified_at, batch_id, path))

    directories.sort(reverse=True)
    for position, (modified_at, batch_id, path) in enumerate(directories):
        expired = now - modified_at > _batch_cache_ttl_seconds
        too_old = position >= _batch_cache_max_sets
        if batch_id != keep_batch_id and (expired or too_old):
            shutil.rmtree(path, ignore_errors=True)


@app.route('/api/pipeline/batch', methods=['POST'])
def api_pipeline_batch():
    """批量处理接口：支持多张图片、文件夹、压缩包上传

    接收 files[] 字段，自动识别：
    - 图像文件：直接处理
    - 压缩包（zip/tar/tar.gz）：解压提取图像后处理
    """
    try:
        files = request.files.getlist('files')
        if not files:
            return jsonify({"error": "No files uploaded"}), 400

        method = request.form.get('method', 'resnet')

        # 收集所有待处理的图像 [(filename, bytes), ...]
        images_to_process = []

        for f in files:
            if not f.filename or f.filename == '':
                continue
            fname = f.filename
            fbytes = f.read()

            if _is_image(fname):
                images_to_process.append((Path(fname).name, fbytes))
            elif _is_archive(fname):
                extracted = _extract_images_from_archive(fbytes, fname)
                images_to_process.extend(extracted)

        if not images_to_process:
            return jsonify({"error": "未找到可处理的图像文件", "total": 0, "success": 0, "failed": 0, "results": []}), 400

        # 并发处理：使用线程池
        results = [None] * len(images_to_process)
        success_count = 0
        failed_count = 0
        batch_id = _next_batch_id()

        max_workers = min(4, len(images_to_process))
        with ThreadPoolExecutor(max_workers=max_workers) as executor:
            future_to_idx = {}
            for idx, (img_name, img_bytes) in enumerate(images_to_process):
                future = executor.submit(_run_single_pipeline, img_name, img_bytes, method)
                future_to_idx[future] = idx

            for future in as_completed(future_to_idx):
                idx = future_to_idx[future]
                try:
                    summary = future.result()
                    _write_batch_item(batch_id, idx, summary)
                    # 前端只返回摘要字段，不含 base64 图片（减小响应体积）
                    results[idx] = {
                        k: v for k, v in summary.items()
                        if k not in ('original_image_base64', 'processed_image_base64')
                    }
                    if not summary.get("overall_status", "").startswith("gateway_failed"):
                        success_count += 1
                    else:
                        failed_count += 1
                except Exception as e:
                    img_name = images_to_process[idx][0]
                    error_item = {
                        "filename": img_name,
                        "defect_class": "error",
                        "calibrated_confidence": 0,
                        "severity": "",
                        "risk_level": "",
                        "overall_status": "error",
                        "pipeline_time_ms": 0,
                        "error": str(e),
                    }
                    _write_batch_item(batch_id, idx, error_item)
                    results[idx] = error_item
                    failed_count += 1

        _write_batch_meta(batch_id, len(images_to_process))
        _cleanup_batch_cache(keep_batch_id=batch_id)

        return jsonify({
            "batch_id": batch_id,
            "total": len(images_to_process),
            "success": success_count,
            "failed": failed_count,
            "results": results,
        })
    except Exception as e:
        import traceback
        traceback.print_exc()
        return jsonify({"error": f"Batch pipeline failed: {e}"}), 500


@app.route('/api/batch/item/<int:batch_id>/<int:idx>', methods=['GET'])
def api_batch_item(batch_id, idx):
    """获取批量结果中单条记录的完整数据（含 base64 图片）"""
    result = _read_batch_item(batch_id, idx)
    if result is None:
        return jsonify({"error": "Not found"}), 404
    return jsonify(result)


@app.route('/api/download/json', methods=['POST'])
def api_download_json():
    """下载 JSON 报告"""
    data = request.get_json(force=True, silent=True)
    if not data:
        return jsonify({"error": "No data"}), 400
    filename = data.get("filename", "report")
    payload = json.dumps(data, indent=2, ensure_ascii=False)
    buf = io.BytesIO(payload.encode('utf-8'))
    safe_name = Path(filename).stem
    return send_file(buf, as_attachment=True, download_name=f"{safe_name}_report.json", mimetype='application/json')


@app.route('/api/download/image', methods=['POST'])
def api_download_image():
    """下载 base64 编码的图像"""
    data = request.get_json(force=True, silent=True)
    if not data or 'base64' not in data:
        return jsonify({"error": "No image data"}), 400
    b64_str = data['base64']
    filename = data.get('filename', 'image.png')
    img_bytes = base64.b64decode(b64_str)
    buf = io.BytesIO(img_bytes)
    return send_file(buf, as_attachment=True, download_name=filename, mimetype='image/png')


@app.route('/api/download/zip/<int:batch_id>', methods=['GET'])
def api_download_zip(batch_id):
    """从缓存中获取完整结果（含 base64 图片）打包为 zip 下载"""
    meta = _read_batch_meta(batch_id)
    full_results = _batch_cache.get(batch_id)
    if not meta and full_results is None:
        return jsonify({"error": "Batch results not found"}), 404

    zip_buf = io.BytesIO()
    with zipfile.ZipFile(zip_buf, 'w', zipfile.ZIP_DEFLATED) as zf:
        if full_results is not None:
            iterable = enumerate(full_results, 1)
            item_count = len(full_results)
        else:
            item_count = int(meta.get("count", 0))
            iterable = ((i, _read_batch_item(batch_id, i - 1)) for i in range(1, item_count + 1))
        for i, r in iterable:
            if r is None:
                continue
            fname = Path(r.get('filename', f'image_{i}')).stem
            report_data = {k: v for k, v in r.items() if k not in ('original_image_base64', 'processed_image_base64')}
            zf.writestr(f"{fname}/report.json", json.dumps(report_data, indent=2, ensure_ascii=False))
            orig = r.get('original_image_base64', '')
            if orig:
                zf.writestr(f"{fname}/original.png", base64.b64decode(orig))
            proc = r.get('processed_image_base64', '')
            if proc:
                zf.writestr(f"{fname}/processed.png", base64.b64decode(proc))

    zip_buf.seek(0)
    return send_file(zip_buf, as_attachment=True, download_name='detection_reports.zip', mimetype='application/zip')


# ══════════════════════════════════════════════════════════════
# 异步批量处理（Redis 可选，回退到内存任务队列）
# ══════════════════════════════════════════════════════════════

def _process_batch_task(task_id, images_to_process, method):
    """后台线程：执行批量 pipeline，更新任务状态"""
    try:
        _task_cache[task_id]["status"] = "processing"

        results = [None] * len(images_to_process)
        success_count = 0
        failed_count = 0
        batch_id = _next_batch_id()
        _task_cache[task_id]["batch_id"] = batch_id

        max_workers = min(4, len(images_to_process))
        with ThreadPoolExecutor(max_workers=max_workers) as executor:
            future_to_idx = {}
            for idx, (img_name, img_bytes) in enumerate(images_to_process):
                future = executor.submit(_run_single_pipeline, img_name, img_bytes, method)
                future_to_idx[future] = idx

            for future in as_completed(future_to_idx):
                idx = future_to_idx[future]
                try:
                    summary = future.result()
                    _write_batch_item(batch_id, idx, summary)
                    results[idx] = {
                        k: v for k, v in summary.items()
                        if k not in ('original_image_base64', 'processed_image_base64')
                    }
                    if not summary.get("overall_status", "").startswith("gateway_failed"):
                        success_count += 1
                    else:
                        failed_count += 1
                except Exception as e:
                    img_name = images_to_process[idx][0]
                    error_item = {
                        "filename": img_name,
                        "defect_class": "error",
                        "calibrated_confidence": 0,
                        "severity": "",
                        "risk_level": "",
                        "overall_status": "error",
                        "pipeline_time_ms": 0,
                        "error": str(e),
                    }
                    _write_batch_item(batch_id, idx, error_item)
                    results[idx] = error_item
                    failed_count += 1
                # 更新进度
                _task_cache[task_id]["completed"] = success_count + failed_count

        _write_batch_meta(batch_id, len(images_to_process))
        _cleanup_batch_cache(keep_batch_id=batch_id)

        _task_cache[task_id].update({
            "status": "completed",
            "success": success_count,
            "failed": failed_count,
            "results": results,
            "batch_id": batch_id,
        })
    except Exception as e:
        _task_cache[task_id]["status"] = "failed"
        _task_cache[task_id]["error"] = str(e)


@app.route('/api/pipeline/batch/async', methods=['POST'])
def api_pipeline_batch_async():
    """异步批量处理：立即返回 task_id，后台执行"""
    global _task_counter
    try:
        files = request.files.getlist('files')
        if not files:
            return jsonify({"error": "No files uploaded"}), 400

        method = request.form.get('method', 'resnet')

        images_to_process = []
        for f in files:
            if not f.filename or f.filename == '':
                continue
            fname = f.filename
            fbytes = f.read()
            if _is_image(fname):
                images_to_process.append((Path(fname).name, fbytes))
            elif _is_archive(fname):
                extracted = _extract_images_from_archive(fbytes, fname)
                images_to_process.extend(extracted)

        if not images_to_process:
            return jsonify({"error": "未找到可处理的图像文件"}), 400

        _task_counter += 1
        task_id = str(_task_counter)
        _task_cache[task_id] = {
            "status": "pending",
            "total": len(images_to_process),
            "completed": 0,
            "success": 0,
            "failed": 0,
            "results": [],
            "batch_id": None,
            "error": None,
            "created_at": time.time(),
        }

        t = threading.Thread(
            target=_process_batch_task,
            args=(task_id, images_to_process, method),
            daemon=True,
        )
        t.start()

        return jsonify({
            "task_id": task_id,
            "status": "pending",
            "total": len(images_to_process),
        })
    except Exception as e:
        return jsonify({"error": f"Async batch failed: {e}"}), 500


@app.route('/api/pipeline/task/<task_id>', methods=['GET'])
def api_pipeline_task(task_id):
    """查询异步任务状态"""
    task = _task_cache.get(task_id)
    if not task:
        return jsonify({"error": "Task not found"}), 404
    return jsonify({
        "task_id": task_id,
        "status": task["status"],
        "total": task["total"],
        "completed": task.get("completed", 0),
        "success": task.get("success", 0),
        "failed": task.get("failed", 0),
        "results": task.get("results", []) if task["status"] == "completed" else [],
        "batch_id": task.get("batch_id"),
        "error": task.get("error"),
    })


# ══════════════════════════════════════════════════════════════
# 画廊：随机展示 JSON 标注 + 图像处理对比
# ══════════════════════════════════════════════════════════════

@app.route('/api/gallery/sample', methods=['GET'])
def api_gallery_sample():
    """随机选取 5 张图像跑 pipeline，返回 JSON 样本 + 图像对比（服务端缓存 5 分钟）"""
    now = time.time()
    if now - _gallery_cache["timestamp"] < _GALLERY_TTL and _gallery_cache["image_samples"]:
        return jsonify({
            "json_samples": _gallery_cache["json_samples"],
            "image_samples": _gallery_cache["image_samples"],
        })

    data_dir = Path(_project_root) / ORIGIN_REL
    all_images = list(data_dir.glob("*.jpg")) + list(data_dir.glob("*.png"))
    if not all_images:
        return jsonify({"error": "未找到源图像", "json_samples": [], "image_samples": []}), 404

    sample_paths = random.sample(all_images, min(5, len(all_images)))

    json_samples = []
    image_samples = []
    for img_path in sample_paths:
        try:
            img_bytes = img_path.read_bytes()
            result = run_pipeline(
                image_bytes=img_bytes,
                filename=img_path.name,
                source="gallery",
                classify_method="resnet",
            )
            # JSON 样本：去掉 base64 字段，减小体积
            json_entry = {k: v for k, v in result.items() if k not in ('original_image_base64', 'processed_image_base64')}
            json_samples.append(json_entry)

            # 图像对比样本：保留 base64 用于前端展示
            image_samples.append({
                "filename": result.get("filename", img_path.name),
                "defect_class": result.get("defect_class", ""),
                "severity": result.get("severity", ""),
                "original_image_base64": result.get("original_image_base64", ""),
                "processed_image_base64": result.get("processed_image_base64", ""),
            })
        except Exception as e:
            print(f"Gallery sample error ({img_path.name}): {e}")

    _gallery_cache["timestamp"] = now
    _gallery_cache["json_samples"] = json_samples
    _gallery_cache["image_samples"] = image_samples

    return jsonify({
        "json_samples": json_samples,
        "image_samples": image_samples,
    })


@app.route('/api/download/gallery/zip', methods=['GET'])
def api_download_gallery_zip():
    """打包下载画廊样本（JSON + 原图 + 处理后图像）"""
    samples = _gallery_cache.get("image_samples", [])
    if not samples:
        return jsonify({"error": "画廊样本为空，请先加载画廊"}), 404

    zip_buf = io.BytesIO()
    with zipfile.ZipFile(zip_buf, 'w', zipfile.ZIP_DEFLATED) as zf:
        for i, r in enumerate(samples, 1):
            fname = Path(r.get('filename', f'gallery_{i}')).stem
            # JSON 报告（从 json_samples 取，或用 image_samples 去掉 base64）
            report = _gallery_cache["json_samples"][i-1] if i-1 < len(_gallery_cache["json_samples"]) else {
                k: v for k, v in r.items() if k not in ('original_image_base64', 'processed_image_base64')
            }
            zf.writestr(f"{fname}/report.json", json.dumps(report, indent=2, ensure_ascii=False))
            orig = r.get('original_image_base64', '')
            if orig:
                zf.writestr(f"{fname}/original.png", base64.b64decode(orig))
            proc = r.get('processed_image_base64', '')
            if proc:
                zf.writestr(f"{fname}/processed.png", base64.b64decode(proc))

    zip_buf.seek(0)
    return send_file(zip_buf, as_attachment=True, download_name='gallery_samples.zip', mimetype='application/zip')


register_agent_routes(app, _project_root)


if __name__ == '__main__':
    print("=" * 50)
    print("  磁痕检验台 MFDet")
    print("  打开浏览器: http://localhost:5000")
    print("=" * 50)
    app.run(host='127.0.0.1', port=5000, debug=False, threaded=True)
