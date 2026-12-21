#!/usr/bin/env python3
"""Record MFDet demo screenshots and video from a running workbench."""

from __future__ import annotations

import argparse
import html
import json
import os
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.request
import zipfile
from pathlib import Path
from typing import Any

from playwright.sync_api import Page, sync_playwright


PROJECT_ROOT = Path(__file__).resolve().parents[2]
OUTPUT_DIR = PROJECT_ROOT / "demo_output"
SCREENSHOT_DIR = OUTPUT_DIR / "screenshots"
INPUT_DIR = OUTPUT_DIR / "input"
VIDEO_NAME = "mfdet-full-demo"
VIEWPORT = {"width": 1920, "height": 1080}
TEST_IMAGE = PROJECT_ROOT / "src" / "tests" / "data" / "crazing_92.jpg"
SOURCE_DIR = PROJECT_ROOT / "src" / "model" / "min_model" / "data" / "origin"
BATCH_ARCHIVE = INPUT_DIR / "mfdet-batch-sample.zip"

DEFECT_CLASSES = [
    "crazing",
    "inclusion",
    "patches",
    "pitted_surface",
    "scratches",
    "rolled-in_scale",
]

OVERLAY_SCRIPT = r"""
(() => {
  const install = () => {
    if (document.getElementById("mfdet-demo-hud")) return;

    const cursor = document.createElement("div");
    cursor.id = "mfdet-demo-cursor";
    cursor.innerHTML = `
      <svg viewBox="0 0 20 28" aria-hidden="true">
        <path d="M2 2 L2 22 L7.2 17.4 L10.7 25 L14 23.4 L10.6 16.1 L17 16.2 Z" />
      </svg>
    `;

    const click = document.createElement("div");
    click.id = "mfdet-demo-click";

    const hud = document.createElement("div");
    hud.id = "mfdet-demo-hud";
    hud.innerHTML = `
      <div class="demo-hud-top">
        <span class="demo-hud-brand">MFDET · 磁痕检验台</span>
        <span class="demo-hud-step">01 / 07</span>
        <span class="demo-hud-title">工作台总览</span>
      </div>
      <div class="demo-hud-subtitle">上传图像或压缩包，运行本地五阶段检测流水线</div>
      <div class="demo-hud-track"><i></i></div>
    `;

    const intro = document.createElement("div");
    intro.id = "mfdet-demo-intro";
    intro.innerHTML = `
      <div class="demo-intro-card">
        <span class="demo-intro-kicker">MFDET · INDUSTRIAL AI INSPECTION WORKBENCH</span>
        <h1>磁痕检验台</h1>
        <p>基于 ResNet-50 与五阶段 Skills 流水线的钢材表面缺陷检测工作台，让每一次判定都有来源、有证据、可追溯。</p>
        <div class="demo-intro-features">
          <span>ResNet-50 六类缺陷</span><i>→</i><span>五阶段 Skills</span><i>→</i><span>双质量门</span><i>→</i><span>JSON 报告</span>
        </div>
      </div>
    `;

    const style = document.createElement("style");
    style.id = "mfdet-demo-style";
    style.textContent = `
      #mfdet-demo-hud, #mfdet-demo-cursor, #mfdet-demo-click, #mfdet-demo-intro {
        box-sizing: border-box;
        pointer-events: none !important;
        font-family: "Noto Sans SC", "Microsoft YaHei", "WenQuanYi Zen Hei", sans-serif;
      }
      #mfdet-demo-hud {
        position: fixed;
        top: 8px;
        left: 50%;
        z-index: 2147483646;
        width: min(760px, calc(100vw - 720px));
        min-width: 520px;
        padding: 7px 16px 10px;
        color: #effbf8;
        background: linear-gradient(135deg, rgba(8, 25, 31, .96), rgba(11, 54, 58, .94));
        border: 1px solid rgba(105, 215, 205, .34);
        border-radius: 10px;
        box-shadow: 0 8px 26px rgba(7, 22, 28, .32);
        backdrop-filter: blur(14px);
        opacity: 0;
        transform: translateX(-50%) translateY(-6px);
        transition: opacity .24s ease, transform .24s ease;
      }
      #mfdet-demo-hud.is-visible { opacity: 1; transform: translateX(-50%) translateY(0); }
      #mfdet-demo-hud .demo-hud-top { display: flex; align-items: center; gap: 10px; min-height: 22px; }
      #mfdet-demo-hud .demo-hud-brand {
        flex: 0 0 auto;
        color: rgba(151, 231, 219, .78);
        font-size: 9px;
        font-weight: 800;
        letter-spacing: .12em;
      }
      #mfdet-demo-hud .demo-hud-step {
        flex: 0 0 auto;
        padding: 2px 7px;
        border-radius: 5px;
        background: rgba(105, 215, 205, .14);
        color: #9bece0;
        font-size: 10px;
        font-weight: 800;
        letter-spacing: .04em;
      }
      #mfdet-demo-hud .demo-hud-title {
        flex: 1 1 auto;
        min-width: 0;
        overflow: hidden;
        text-overflow: ellipsis;
        white-space: nowrap;
        color: #fff;
        font-size: 14px;
        font-weight: 800;
      }
      #mfdet-demo-hud .demo-hud-subtitle {
        margin-top: 2px;
        overflow: hidden;
        text-overflow: ellipsis;
        white-space: nowrap;
        color: rgba(230, 247, 243, .76);
        font-size: 11px;
      }
      #mfdet-demo-hud .demo-hud-track {
        position: absolute;
        left: 16px;
        right: 16px;
        bottom: 4px;
        height: 2px;
        border-radius: 999px;
        overflow: hidden;
        background: rgba(255, 255, 255, .12);
      }
      #mfdet-demo-hud .demo-hud-track i {
        display: block;
        width: 0;
        height: 100%;
        border-radius: inherit;
        background: linear-gradient(90deg, #0f8e86, #69d7cd, #f0bd72);
        transition: width .45s ease;
      }
      #mfdet-demo-cursor {
        position: fixed;
        z-index: 2147483647;
        left: 50%;
        top: 50%;
        width: 21px;
        height: 29px;
        margin-left: -2px;
        margin-top: -2px;
        transform-origin: 2px 2px;
        filter: drop-shadow(0 2px 4px rgba(4, 18, 20, .32));
        opacity: 0;
        transition: left .075s linear, top .075s linear, opacity .2s ease, transform .12s ease;
      }
      #mfdet-demo-cursor.is-visible { opacity: 1; }
      #mfdet-demo-cursor.is-down { transform: scale(.86); }
      #mfdet-demo-cursor svg { display: block; width: 21px; height: 29px; }
      #mfdet-demo-cursor path { fill: #fff; stroke: #0b3335; stroke-width: 1.5; stroke-linejoin: round; }
      #mfdet-demo-click {
        position: fixed;
        z-index: 2147483645;
        width: 16px;
        height: 16px;
        border: 2px solid rgba(105, 215, 205, .88);
        border-radius: 50%;
        opacity: 0;
        transform: translate(-50%, -50%) scale(.6);
      }
      #mfdet-demo-click.is-active { animation: mfdet-click-pulse .42s ease-out; }
      @keyframes mfdet-click-pulse {
        0% { opacity: .95; transform: translate(-50%, -50%) scale(.6); }
        100% { opacity: 0; transform: translate(-50%, -50%) scale(2.8); }
      }
      #mfdet-demo-intro {
        position: fixed;
        inset: 0;
        z-index: 2147483647;
        display: flex;
        align-items: center;
        justify-content: center;
        padding: 40px;
        background:
          radial-gradient(circle at 75% 26%, rgba(105, 215, 205, .18), transparent 34%),
          linear-gradient(135deg, #07171c 0%, #0a2228 55%, #0d2d32 100%);
        opacity: 0;
        visibility: hidden;
        transition: opacity .45s ease, visibility .45s ease;
      }
      #mfdet-demo-intro.is-visible { opacity: 1; visibility: visible; }
      #mfdet-demo-intro::before {
        content: "";
        position: absolute;
        inset: 0;
        background-image:
          linear-gradient(rgba(116, 222, 210, .06) 1px, transparent 1px),
          linear-gradient(90deg, rgba(116, 222, 210, .06) 1px, transparent 1px);
        background-size: 40px 40px;
        mask-image: radial-gradient(circle at 50% 50%, #000 0%, transparent 72%);
      }
      #mfdet-demo-intro .demo-intro-card {
        position: relative;
        width: min(1040px, 92vw);
        padding: 56px 64px;
        border-radius: 26px;
        text-align: center;
        color: #f1fbf8;
        background: linear-gradient(145deg, rgba(255, 255, 255, .11), rgba(255, 255, 255, .04));
        border: 1px solid rgba(147, 232, 220, .22);
        box-shadow: 0 30px 100px rgba(0, 0, 0, .36);
        backdrop-filter: blur(18px);
      }
      #mfdet-demo-intro .demo-intro-kicker {
        color: #8ce7da;
        font-size: 13px;
        font-weight: 800;
        letter-spacing: .16em;
      }
      #mfdet-demo-intro h1 {
        margin: 18px 0 14px;
        font-size: 66px;
        line-height: 1.15;
        letter-spacing: .06em;
        color: #fff;
      }
      #mfdet-demo-intro p {
        max-width: 820px;
        margin: 0 auto;
        color: rgba(228, 246, 242, .82);
        font-size: 18px;
        line-height: 1.8;
      }
      #mfdet-demo-intro .demo-intro-features {
        display: flex;
        align-items: center;
        justify-content: center;
        flex-wrap: wrap;
        gap: 10px;
        margin-top: 30px;
      }
      #mfdet-demo-intro .demo-intro-features span {
        padding: 9px 15px;
        border-radius: 999px;
        background: rgba(105, 215, 205, .12);
        border: 1px solid rgba(105, 215, 205, .25);
        color: #e7fbf7;
        font-size: 13px;
        font-weight: 700;
      }
      #mfdet-demo-intro .demo-intro-features i { color: #f0bd72; font-style: normal; }
    `;

    document.head.appendChild(style);
    document.body.append(hud, cursor, click, intro);

    let introTimer = null;

    window.__demoSetStep = (step, total, title, subtitle) => {
      hud.classList.add("is-visible");
      hud.querySelector(".demo-hud-step").textContent =
        `${String(step).padStart(2, "0")} / ${String(total).padStart(2, "0")}`;
      hud.querySelector(".demo-hud-title").textContent = title || "";
      hud.querySelector(".demo-hud-subtitle").textContent = subtitle || "";
      hud.querySelector(".demo-hud-track i").style.width =
        `${Math.max(0, Math.min(100, (Number(step) / Number(total)) * 100))}%`;
      hud.style.transform = "translateX(-50%) translateY(4px)";
      requestAnimationFrame(() => { hud.style.transform = "translateX(-50%) translateY(0)"; });
    };

    window.__demoIntro = (title, subtitle, visibleMs = 2400) => {
      intro.querySelector("h1").textContent = title;
      intro.querySelector("p").textContent = subtitle;
      intro.classList.add("is-visible");
      if (introTimer) clearTimeout(introTimer);
      introTimer = setTimeout(() => intro.classList.remove("is-visible"), Number(visibleMs));
    };

    window.addEventListener("mousemove", event => {
      cursor.style.left = `${event.clientX}px`;
      cursor.style.top = `${event.clientY}px`;
      cursor.classList.add("is-visible");
    }, { passive: true });
    window.addEventListener("mousedown", event => {
      cursor.classList.add("is-down");
      click.style.left = `${event.clientX}px`;
      click.style.top = `${event.clientY}px`;
      click.classList.remove("is-active");
      void click.offsetWidth;
      click.classList.add("is-active");
    }, { passive: true });
    window.addEventListener("mouseup", () => cursor.classList.remove("is-down"), { passive: true });
  };

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", install, { once: true });
  } else {
    install();
  }
})();
"""


def prepare_batch_archive() -> None:
    INPUT_DIR.mkdir(parents=True, exist_ok=True)
    picked: dict[str, str] = {}
    with zipfile.ZipFile(BATCH_ARCHIVE, "w", zipfile.ZIP_DEFLATED) as target:
        for image_path in sorted(SOURCE_DIR.iterdir()):
            if not image_path.is_file():
                continue
            name = image_path.name
            if not name.lower().endswith((".jpg", ".jpeg", ".png")):
                continue
            defect_class = name.rsplit("_", 1)[0]
            if defect_class in DEFECT_CLASSES and defect_class not in picked:
                picked[defect_class] = name
                target.write(image_path, arcname=name)
            if len(picked) == len(DEFECT_CLASSES):
                break
    if len(picked) != len(DEFECT_CLASSES):
        raise RuntimeError(f"测试压缩包缺少缺陷类别：{sorted(set(DEFECT_CLASSES) - set(picked))}")


def wait_for_server(base_url: str, timeout_seconds: float = 30.0) -> None:
    deadline = time.time() + timeout_seconds
    last_error: Exception | None = None
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(f"{base_url}/api/health", timeout=3) as response:
                if response.status == 200:
                    return
        except Exception as exc:  # noqa: BLE001
            last_error = exc
        time.sleep(0.5)
    raise RuntimeError(f"无法连接 MFDet 服务：{base_url}；最后错误：{last_error}")


def warm_gallery(base_url: str) -> None:
    try:
        with urllib.request.urlopen(f"{base_url}/api/gallery/sample", timeout=120) as response:
            response.read()
    except Exception as exc:  # noqa: BLE001
        print(f"提示：样本库预热失败，录制时将实时加载。{exc}", file=sys.stderr)


def move_to(page: Page, locator: Any, steps: int = 18) -> None:
    locator.scroll_into_view_if_needed()
    box = locator.bounding_box()
    if not box:
        return
    page.mouse.move(
        box["x"] + box["width"] / 2,
        box["y"] + box["height"] / 2,
        steps=steps,
    )
    page.wait_for_timeout(160)


def click_locator(page: Page, locator: Any) -> None:
    move_to(page, locator)
    box = locator.bounding_box()
    if not box:
        locator.click()
        return
    page.mouse.click(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)


def choose_file(page: Page, path: Path, button_name: str = "选择文件") -> None:
    button = page.get_by_role("button", name=button_name, exact=True).first
    move_to(page, button)
    with page.expect_file_chooser() as file_chooser_info:
        button.click()
    file_chooser_info.value.set_files(str(path))
    page.wait_for_timeout(650)


def capture_static_screenshots(browser: Any, base_url: str) -> None:
    SCREENSHOT_DIR.mkdir(parents=True, exist_ok=True)
    context = browser.new_context(
        viewport=VIEWPORT,
        screen=VIEWPORT,
        device_scale_factor=1,
        locale="zh-CN",
    )
    page = context.new_page()
    page.goto(base_url, wait_until="networkidle")
    page.wait_for_timeout(600)
    page.screenshot(path=str(SCREENSHOT_DIR / "01-workbench.png"))

    page.locator("input[type=file]").first.set_input_files(str(TEST_IMAGE))
    page.wait_for_timeout(650)
    page.screenshot(path=str(SCREENSHOT_DIR / "02-single-upload.png"))

    page.locator("button.run-button").click()
    page.wait_for_selector(".verdict-result", timeout=180000)
    page.wait_for_timeout(1300)
    page.screenshot(path=str(SCREENSHOT_DIR / "03-single-result.png"))

    page.evaluate("window.scrollTo(0, document.body.scrollHeight - window.innerHeight)")
    page.wait_for_timeout(350)
    page.screenshot(path=str(SCREENSHOT_DIR / "04-evidence-panel.png"))

    page.locator(".panel-tab", has_text="样本库").click()
    page.wait_for_selector(".json-gallery", timeout=120000)
    page.wait_for_timeout(700)
    page.evaluate("document.querySelector('.lower-workspace').scrollIntoView({block: 'start'})")
    page.wait_for_timeout(350)
    page.screenshot(path=str(SCREENSHOT_DIR / "05-sample-library.png"))

    page.evaluate("window.scrollTo(0, 0)")
    page.wait_for_timeout(450)
    page.locator("input[type=file]").first.set_input_files(str(BATCH_ARCHIVE))
    page.wait_for_timeout(650)
    page.screenshot(path=str(SCREENSHOT_DIR / "06-batch-upload.png"))

    page.locator("button.run-button").click()
    page.wait_for_selector(".batch-table", timeout=180000)
    page.wait_for_timeout(900)
    page.evaluate("window.scrollTo(0, 330)")
    page.wait_for_timeout(350)
    page.screenshot(path=str(SCREENSHOT_DIR / "07-batch-results.png"))

    page.locator(".batch-table tbody tr.batch-row").first.click()
    page.wait_for_selector(".row-detail .detail-grid", timeout=60000)
    page.wait_for_timeout(700)
    page.evaluate(
        """
        () => {
          const detail = document.querySelector('.row-detail');
          if (!detail) return;
          const top = detail.getBoundingClientRect().top + window.scrollY;
          window.scrollTo(0, Math.max(0, top - 250));
        }
        """
    )
    page.wait_for_timeout(350)
    page.screenshot(path=str(SCREENSHOT_DIR / "08-batch-detail.png"))
    context.close()


def _fetch_json(url: str) -> dict[str, Any]:
    with urllib.request.urlopen(url, timeout=15) as response:
        return json.loads(response.read().decode("utf-8"))


def capture_api_evidence(browser: Any, base_url: str) -> None:
    health = _fetch_json(f"{base_url}/api/health")
    status_payload = _fetch_json(f"{base_url}/api/agent/status")
    tools_payload = _fetch_json(f"{base_url}/api/agent/tools")
    tools = tools_payload.get("tools", [])
    status_data = status_payload.get("data", {})
    checkpoint = status_data.get("active_checkpoint", {})
    checkpoint_size_mb = round(float(checkpoint.get("size_bytes") or 0) / 1024 / 1024, 1)
    tool_zh = {
        "mfdet.status": "运行状态、活动模型与工具清单",
        "mfdet.models_list": "模型 checkpoint 与评估历史",
        "mfdet.jobs_list": "最近异步 Job 列表",
        "mfdet.jobs_get": "单个 Job 的进度、结果与日志",
        "mfdet.training_start": "启动 ResNet-50 微调，生成候选模型",
        "mfdet.evaluation_start": "在独立清单上评估模型",
        "mfdet.deployment_verify": "验证活动模型、前端构建与真实推理",
        "mfdet.model_activate": "确认后激活候选模型并热切换",
        "mfdet.deployment_rollback": "确认后回滚部署并复验",
        "mfdet.pipeline_run": "执行单图完整检测流水线",
        "mfdet.pipeline_batch": "执行压缩包或多图批量检测",
    }
    def schema_summary(tool: dict[str, Any]) -> str:
        schema = tool.get("input_schema") if isinstance(tool.get("input_schema"), dict) else {}
        required = [str(item) for item in schema.get("required", [])]
        properties = list((schema.get("properties") or {}).keys())
        head = "必填：" + ", ".join(required) if required else "无必填参数"
        return head + (" · 参数：" + ", ".join(str(item) for item in properties) if properties else "")

    tool_rows = "".join(
        f"""<div class="tool-row">
          <code>{html.escape(str(tool.get('name', '')))}</code>
          <div><strong>{html.escape(tool_zh.get(str(tool.get('name', '')), '受控 Agent 工具'))}</strong>
          <span>{html.escape(schema_summary(tool))}</span></div>
        </div>"""
        for tool in tools
    )
    raw_status = json.dumps(status_payload, ensure_ascii=False, indent=2)
    template = """<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8"><style>
* { box-sizing: border-box; }
html, body { margin: 0; width: 100%; height: 100%; overflow: hidden; }
body {
  font-family: "Noto Sans SC", "Microsoft YaHei", "WenQuanYi Zen Hei", sans-serif;
  color: #e9f7f4;
  background: radial-gradient(circle at 82% 10%, rgba(61, 180, 164, .17), transparent 30%),
              linear-gradient(135deg, #07171c 0%, #0a2228 54%, #0d2b30 100%);
  padding: 42px 54px 36px;
}
header { display: flex; align-items: flex-end; justify-content: space-between; margin-bottom: 24px; }
.kicker { color: #77d8cc; font-size: 13px; font-weight: 800; letter-spacing: .16em; }
h1 { margin: 8px 0 4px; font-size: 34px; letter-spacing: .03em; }
.subtitle { color: rgba(225, 244, 240, .72); font-size: 15px; }
.live { padding: 9px 14px; border-radius: 999px; border: 1px solid rgba(240, 189, 114, .42);
        color: #f5c885; background: rgba(240, 189, 114, .1); font-size: 13px; font-weight: 800; }
.metrics { display: grid; grid-template-columns: repeat(5, 1fr); gap: 14px; margin-bottom: 18px; }
.metric { padding: 16px 18px; border-radius: 14px; background: rgba(255,255,255,.055);
          border: 1px solid rgba(122, 218, 207, .17); }
.metric span { display: block; color: rgba(220, 241, 237, .62); font-size: 12px; margin-bottom: 7px; }
.metric strong { font-size: 21px; color: #fff; }
.metric small { display: block; margin-top: 5px; color: #8fe1d6; font-size: 12px; }
.grid { display: grid; grid-template-columns: 1.02fr 1.25fr; gap: 18px; }
.card { border-radius: 16px; background: rgba(6, 19, 23, .62); border: 1px solid rgba(122, 218, 207, .18);
        box-shadow: 0 18px 50px rgba(0, 0, 0, .18); overflow: hidden; }
.card-head { display: flex; justify-content: space-between; align-items: center; padding: 14px 18px;
             background: rgba(255,255,255,.045); border-bottom: 1px solid rgba(122, 218, 207, .12); }
.card-head b { font-size: 15px; }
.card-head code { color: #f0bd72; font-size: 13px; }
pre { margin: 0; padding: 18px; font-size: 13px; line-height: 1.55; color: #c9ebe5;
      font-family: "DejaVu Sans Mono", "Noto Sans Mono", monospace; white-space: pre-wrap; }
.tools { padding: 8px 14px 12px; }
.tool-row { display: grid; grid-template-columns: 205px 1fr; align-items: center; gap: 12px;
            padding: 8px 4px; border-bottom: 1px solid rgba(122, 218, 207, .09); }
.tool-row:last-child { border-bottom: 0; }
.tool-row code { color: #85dfd3; font-size: 13px; font-family: "DejaVu Sans Mono", monospace; }
.tool-row strong { display: block; font-size: 13px; color: #f4fbf9; }
.tool-row span { display: block; color: rgba(143, 225, 214, .65); font-size: 11px; white-space: nowrap;
                 overflow: hidden; text-overflow: ellipsis; }
.note { margin-top: 16px; padding: 12px 16px; border-radius: 12px; color: rgba(226, 244, 240, .72);
        background: rgba(255, 255, 255, .035); border: 1px solid rgba(122, 218, 207, .12); font-size: 13px; }
.note b { color: #f0bd72; }
</style></head><body>
<header>
  <div>
    <div class="kicker">MFDET · BACKEND RUNNING EVIDENCE</div>
    <h1>API 与 Agent Runtime 状态</h1>
    <div class="subtitle">Flask REST API + 持久化 Job + 受控 MLOps 工具 · 本地服务实时响应</div>
  </div>
  <div class="live">LIVE API EVIDENCE · 非独立后台 UI</div>
</header>
<section class="metrics">
  <div class="metric"><span>Health</span><strong>__HEALTH_STATUS__</strong><small>__SERVICE__</small></div>
  <div class="metric"><span>Runtime</span><strong>__RUNTIME__</strong><small>version __RUNTIME_VERSION__</small></div>
  <div class="metric"><span>Active Model</span><strong>ResNet-50</strong><small>__CHECKPOINT__ · __CHECKPOINT_MB__ MB</small></div>
  <div class="metric"><span>Agent Tools</span><strong>__TOOL_COUNT__</strong><small>受控 MLOps / 检测工具</small></div>
  <div class="metric"><span>Frontend Build</span><strong>__FRONTEND_BUILT__</strong><small>Vue 3 + Vite 已构建</small></div>
</section>
<section class="grid">
  <div class="card">
    <div class="card-head"><b>实时状态响应</b><code>GET /api/agent/status</code></div>
    <pre>__RAW_STATUS__</pre>
  </div>
  <div class="card">
    <div class="card-head"><b>工具注册表</b><code>GET /api/agent/tools · __TOOL_COUNT__ tools</code></div>
    <div class="tools">__TOOL_ROWS__</div>
  </div>
</section>
<div class="note"><b>说明：</b>项目当前形态为 Vue 检测工作台 + Flask API + Agent Runtime，不包含独立的后台管理页面；本图展示的是本地服务实时 API 返回，而非伪造的管理后台。</div>
</body></html>"""
    replacements = {
        "__HEALTH_STATUS__": str(health.get("status", "unknown")).upper(),
        "__SERVICE__": html.escape(str(health.get("service", ""))),
        "__RUNTIME__": html.escape(str(status_data.get("runtime", "unknown"))),
        "__RUNTIME_VERSION__": html.escape(str(status_data.get("version", "-"))),
        "__CHECKPOINT__": html.escape(str(checkpoint.get("name", "unknown"))),
        "__CHECKPOINT_MB__": str(checkpoint_size_mb),
        "__TOOL_COUNT__": str(len(tools)),
        "__FRONTEND_BUILT__": "YES" if health.get("frontend_built") else "NO",
        "__RAW_STATUS__": html.escape(raw_status),
        "__TOOL_ROWS__": tool_rows,
    }
    for key, value in replacements.items():
        template = template.replace(key, value)
    context = browser.new_context(viewport=VIEWPORT, screen=VIEWPORT, device_scale_factor=1, locale="zh-CN")
    page = context.new_page()
    page.set_content(template, wait_until="load")
    page.wait_for_timeout(250)
    page.screenshot(path=str(SCREENSHOT_DIR / "09-agent-runtime-api.png"))
    context.close()


def record_video(browser: Any, base_url: str, raw_dir: Path) -> Path:
    raw_dir.mkdir(parents=True, exist_ok=True)
    context = browser.new_context(
        viewport=VIEWPORT,
        screen=VIEWPORT,
        device_scale_factor=1,
        locale="zh-CN",
        record_video_dir=str(raw_dir),
        record_video_size=VIEWPORT,
    )
    context.add_init_script(OVERLAY_SCRIPT)
    page = context.new_page()
    page.goto(base_url, wait_until="networkidle")
    video = page.video
    page.wait_for_timeout(700)

    page.evaluate(
        """() => window.__demoIntro(
          "磁痕检验台",
          "基于 ResNet-50 与五阶段 Skills 流水线的钢材表面缺陷检测工作台，让每一次判定都有来源、有证据、可追溯。",
          2400
        )"""
    )
    page.wait_for_timeout(2500)
    page.evaluate(
        """() => window.__demoSetStep(
          1, 7,
          "工作台总览",
          "选择单图、文件夹或压缩包，启动本地 Gateway 与五阶段 Skills 流水线"
        )"""
    )
    page.wait_for_timeout(1700)

    choose_file(page, TEST_IMAGE)
    page.evaluate(
        """() => window.__demoSetStep(
          2, 7,
          "单图检测",
          "上传测试集图像 crazing_92.jpg，选择 ResNet-50 微调模型"
        )"""
    )
    page.wait_for_timeout(1400)
    click_locator(page, page.locator("button.run-button"))
    page.wait_for_selector(".verdict-result", timeout=180000)
    page.wait_for_timeout(1200)
    page.evaluate(
        """() => window.__demoSetStep(
          3, 7,
          "单图检测结果",
          "裂纹 · 校准置信度 100.0% · 严重程度「严重」· 风险等级「高风险」"
        )"""
    )
    move_to(page, page.locator(".verdict-panel"))
    page.wait_for_timeout(2300)

    page.evaluate("window.scrollTo({top: 560, behavior: 'smooth'})")
    page.wait_for_timeout(900)
    page.evaluate(
        """() => window.__demoSetStep(
          4, 7,
          "检测证据与流程审计",
          "Gateway、预处理、分类、严重程度、置信度校准与两道质量门全程留痕"
        )"""
    )
    move_to(page, page.locator(".report-section").first)
    page.wait_for_timeout(2600)

    page.evaluate("window.scrollTo({top: 0, behavior: 'smooth'})")
    page.wait_for_timeout(700)
    click_locator(page, page.locator(".panel-tab", has_text="样本库").first)
    page.wait_for_selector(".json-gallery", timeout=120000)
    page.wait_for_timeout(900)
    page.evaluate(
        """() => window.__demoSetStep(
          5, 7,
          "样本库与图像对比",
          "结构化检测结果 + 原始图像 / CLAHE 预处理图像并排对比"
        )"""
    )
    page.evaluate("document.querySelector('.lower-workspace').scrollIntoView({block: 'start'})")
    page.wait_for_timeout(800)
    page.mouse.wheel(0, 280)
    page.wait_for_timeout(2300)

    page.evaluate("window.scrollTo({top: 0, behavior: 'smooth'})")
    page.wait_for_timeout(700)
    choose_file(page, BATCH_ARCHIVE)
    page.evaluate(
        """() => window.__demoSetStep(
          6, 7,
          "批量检测",
          "上传包含 6 类缺陷示例的压缩包，系统自动解压并批量运行流水线"
        )"""
    )
    page.wait_for_timeout(1300)
    click_locator(page, page.locator("button.run-button"))
    page.wait_for_selector(".batch-table", timeout=180000)
    page.wait_for_timeout(900)
    page.evaluate(
        """() => window.__demoSetStep(
          7, 7,
          "批量结果与单条追溯",
          "6 / 6 处理成功；展开任意记录可查看原图、预处理、完整 JSON 与下载入口"
        )"""
    )
    page.evaluate("window.scrollTo({top: 320, behavior: 'smooth'})")
    page.wait_for_timeout(900)
    click_locator(page, page.locator(".batch-table tbody tr.batch-row").first)
    page.wait_for_selector(".row-detail .detail-grid", timeout=60000)
    page.wait_for_timeout(900)
    page.evaluate(
        """
        () => {
          const detail = document.querySelector('.row-detail');
          if (!detail) return;
          const top = detail.getBoundingClientRect().top + window.scrollY;
          window.scrollTo({top: Math.max(0, top - 245), behavior: 'smooth'});
        }
        """
    )
    page.wait_for_timeout(2400)

    page.evaluate(
        """() => window.__demoSetStep(
          7, 7,
          "MFDet · 磁痕检验台",
          "本地推理 · ResNet-50 六类缺陷 · 五阶段 Skills + 双质量门"
        )"""
    )
    page.wait_for_timeout(1800)
    context.close()
    raw_path = Path(video.path())
    if not raw_path.is_file() or raw_path.stat().st_size == 0:
        raise RuntimeError("Playwright 未生成有效视频文件")
    return raw_path


def find_ffmpeg() -> str | None:
    candidates = [
        os.environ.get("FFMPEG_PATH", ""),
        shutil.which("ffmpeg") or "",
        "/tmp/imageio_ffmpeg_pkg/imageio_ffmpeg/binaries/ffmpeg-linux-x86_64-v9.0.2",
    ]
    for candidate in candidates:
        if candidate and Path(candidate).is_file():
            return candidate
    return None


def convert_video(raw_path: Path) -> tuple[Path, Path]:
    mp4_path = OUTPUT_DIR / f"{VIDEO_NAME}.mp4"
    webm_path = OUTPUT_DIR / f"{VIDEO_NAME}.webm"
    ffmpeg = find_ffmpeg()
    if not ffmpeg:
        shutil.copy2(raw_path, webm_path)
        print("提示：未找到 FFmpeg，仅保留 Playwright WebM 视频。", file=sys.stderr)
        return mp4_path if mp4_path.exists() else webm_path, webm_path

    webm_result = subprocess.run(
        [ffmpeg, "-y", "-hide_banner", "-loglevel", "error", "-i", str(raw_path), "-c", "copy", str(webm_path)],
        capture_output=True,
        text=True,
    )
    if webm_result.returncode != 0:
        raise RuntimeError(f"WebM 转封装失败：{webm_result.stderr}")

    mp4_result = subprocess.run(
        [
            ffmpeg,
            "-y",
            "-hide_banner",
            "-loglevel",
            "error",
            "-i",
            str(raw_path),
            "-c:v",
            "libx264",
            "-preset",
            "slow",
            "-crf",
            "16",
            "-profile:v",
            "high",
            "-level",
            "4.1",
            "-pix_fmt",
            "yuv420p",
            "-movflags",
            "+faststart",
            "-an",
            str(mp4_path),
        ],
        capture_output=True,
        text=True,
    )
    if mp4_result.returncode != 0:
        raise RuntimeError(f"MP4 转码失败：{mp4_result.stderr}")
    return mp4_path, webm_path


def main() -> int:
    parser = argparse.ArgumentParser(description="录制 MFDet 实操视频与截图")
    parser.add_argument("--base-url", default=os.environ.get("MFDET_DEMO_URL", "http://127.0.0.1:5055"))
    parser.add_argument("--skip-video", action="store_true")
    parser.add_argument("--skip-screenshots", action="store_true")
    args = parser.parse_args()

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    SCREENSHOT_DIR.mkdir(parents=True, exist_ok=True)
    INPUT_DIR.mkdir(parents=True, exist_ok=True)
    prepare_batch_archive()
    wait_for_server(args.base_url)
    warm_gallery(args.base_url)

    raw_video_path: Path | None = None
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(
            headless=True,
            args=[
                "--no-sandbox",
                "--font-render-hinting=none",
                "--disable-dev-shm-usage",
                "--force-color-profile=srgb",
            ],
        )
        try:
            if not args.skip_screenshots:
                capture_static_screenshots(browser, args.base_url)
                capture_api_evidence(browser, args.base_url)
            if not args.skip_video:
                raw_video_path = record_video(browser, args.base_url, OUTPUT_DIR / ".raw-video")
        finally:
            browser.close()

    result: dict[str, Any] = {
        "screenshots": sorted(path.name for path in SCREENSHOT_DIR.glob("*.png")),
        "batch_archive": str(BATCH_ARCHIVE),
    }
    if raw_video_path:
        mp4_path, webm_path = convert_video(raw_video_path)
        result["video_mp4"] = str(mp4_path)
        result["video_webm"] = str(webm_path)
        shutil.rmtree(raw_video_path.parent, ignore_errors=True)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
