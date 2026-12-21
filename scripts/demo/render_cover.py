#!/usr/bin/env python3
"""Render the MFDet project cover from real workbench screenshots."""

from __future__ import annotations

import base64
import io
from pathlib import Path

from PIL import Image
from playwright.sync_api import sync_playwright


PROJECT_ROOT = Path(__file__).resolve().parents[2]
OUTPUT_DIR = PROJECT_ROOT / "demo_output"
SCREENSHOT_DIR = OUTPUT_DIR / "screenshots"
COVER_PNG = OUTPUT_DIR / "project-cover.png"
COVER_JPG = OUTPUT_DIR / "project-cover-1280.jpg"
VIEWPORT = {"width": 2560, "height": 1440}


def data_uri(path: Path) -> str:
    encoded = base64.b64encode(path.read_bytes()).decode("ascii")
    return f"data:image/png;base64,{encoded}"


def build_html() -> str:
    main_shot = data_uri(SCREENSHOT_DIR / "03-single-result.png")
    batch_shot = data_uri(SCREENSHOT_DIR / "08-batch-detail.png")
    return f"""<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<style>
  * {{ box-sizing: border-box; }}
  html, body {{ margin: 0; width: 2560px; height: 1440px; overflow: hidden; }}
  body {{
    position: relative;
    font-family: "Noto Sans SC", "Microsoft YaHei", "WenQuanYi Zen Hei", sans-serif;
    color: #edf9f6;
    background:
      radial-gradient(circle at 78% 22%, rgba(71, 196, 178, .18), transparent 31%),
      radial-gradient(circle at 18% 82%, rgba(240, 189, 114, .09), transparent 28%),
      linear-gradient(135deg, #051318 0%, #082026 48%, #0b2e33 100%);
  }}
  .grid {{
    position: absolute; inset: 0;
    background-image:
      linear-gradient(rgba(126, 227, 214, .055) 1px, transparent 1px),
      linear-gradient(90deg, rgba(126, 227, 214, .055) 1px, transparent 1px);
    background-size: 64px 64px;
    mask-image: radial-gradient(circle at 58% 48%, #000 0%, rgba(0,0,0,.6) 55%, transparent 88%);
  }}
  .beam {{
    position: absolute; width: 760px; height: 760px; right: 130px; top: 70px;
    border-radius: 50%; background: rgba(83, 214, 196, .07);
    filter: blur(100px);
  }}
  .content {{
    position: absolute; left: 142px; top: 118px; width: 1080px; z-index: 5;
  }}
  .brand-row {{ display: flex; align-items: center; gap: 22px; margin-bottom: 52px; }}
  .mark {{
    width: 74px; height: 74px; border-radius: 19px;
    display: grid; place-items: center;
    color: #06191d; font-size: 34px; font-weight: 900; letter-spacing: -.06em;
    background: linear-gradient(145deg, #9ef1e6, #38bbaa 65%, #f3c47e 150%);
    box-shadow: 0 18px 52px rgba(70, 207, 188, .26);
  }}
  .kicker {{
    color: #87dfd4; font-size: 25px; font-weight: 800; letter-spacing: .2em;
  }}
  .kicker-sub {{
    margin-top: 8px; color: rgba(222, 244, 240, .55); font-size: 19px; letter-spacing: .08em;
  }}
  h1 {{
    margin: 0;
    font-size: 158px; line-height: 1.02; font-weight: 900; letter-spacing: .015em;
    background: linear-gradient(115deg, #ffffff 0%, #e8fffb 46%, #7ee3d6 100%);
    -webkit-background-clip: text; color: transparent;
    text-shadow: 0 22px 70px rgba(0, 0, 0, .24);
  }}
  .subtitle {{
    margin-top: 20px; font-size: 45px; font-weight: 700; letter-spacing: .05em; color: #f2fbf9;
  }}
  .subtitle span {{ color: #f0bd72; }}
  .tagline-wrap {{
    display: flex; gap: 24px; margin-top: 54px; align-items: stretch;
  }}
  .bar {{ width: 7px; border-radius: 999px; background: linear-gradient(180deg, #73dacc, #f0bd72); }}
  .tagline {{
    color: rgba(230, 247, 243, .82); font-size: 31px; line-height: 1.62; font-weight: 500;
  }}
  .tagline strong {{ color: #fff; font-weight: 800; }}
  .pills {{ display: flex; flex-wrap: wrap; gap: 15px; margin-top: 43px; }}
  .pill {{
    padding: 13px 22px; border-radius: 999px;
    border: 1px solid rgba(131, 226, 214, .25);
    background: rgba(120, 220, 207, .085);
    color: #dcf8f3; font-size: 23px; font-weight: 700;
  }}
  .pill.hot {{
    border-color: rgba(240, 189, 114, .39); background: rgba(240, 189, 114, .11); color: #ffd8a0;
  }}
  .stats {{ display: grid; grid-template-columns: repeat(3, 1fr); gap: 18px; margin-top: 54px; }}
  .stat {{
    padding: 24px 27px 22px; border-radius: 22px;
    background: rgba(255,255,255,.052);
    border: 1px solid rgba(128, 226, 214, .17);
    box-shadow: inset 0 1px 0 rgba(255,255,255,.05);
  }}
  .stat strong {{
    display: block; font-size: 58px; line-height: 1; color: #fff; letter-spacing: -.02em;
  }}
  .stat strong em {{ font-style: normal; color: #77ded1; }}
  .stat span {{ display: block; margin-top: 12px; color: rgba(215, 241, 236, .63); font-size: 21px; }}
  .footer {{
    margin-top: 48px; color: rgba(207, 237, 232, .5);
    font-size: 20px; letter-spacing: .09em; font-weight: 600;
  }}
  .stack {{ position: absolute; inset: 0; z-index: 3; }}
  .window {{
    position: absolute; overflow: hidden; border-radius: 27px;
    background: #0b2025;
    border: 2px solid rgba(141, 235, 222, .28);
    box-shadow: 0 46px 130px rgba(0, 0, 0, .55), 0 0 0 1px rgba(255,255,255,.04) inset;
  }}
  .window.main {{
    left: 1235px; top: 118px; width: 1190px; transform: rotate(-1.25deg);
  }}
  .window.secondary {{
    left: 1510px; top: 752px; width: 925px; transform: rotate(1.75deg);
    border-color: rgba(240, 189, 114, .32);
  }}
  .chrome {{
    height: 55px; display: flex; align-items: center; justify-content: space-between;
    padding: 0 22px; background: linear-gradient(90deg, #0c252b, #11373c);
    border-bottom: 1px solid rgba(141, 235, 222, .13);
  }}
  .dots {{ display: flex; gap: 9px; }}
  .dots i {{ width: 11px; height: 11px; border-radius: 50%; background: #49666a; display: block; }}
  .dots i:first-child {{ background: #e7a95e; }}
  .dots i:nth-child(2) {{ background: #5bc6b8; }}
  .chrome b {{ font-size: 17px; color: rgba(224, 245, 241, .72); letter-spacing: .03em; }}
  .window img {{ display: block; width: 100%; height: auto; }}
  .badge {{
    position: absolute; right: 78px; top: 72px; z-index: 8;
    padding: 16px 25px; border-radius: 999px;
    background: rgba(8, 28, 33, .82); border: 1px solid rgba(240, 189, 114, .38);
    color: #ffd49a; font-size: 22px; font-weight: 800; letter-spacing: .06em;
    box-shadow: 0 20px 50px rgba(0,0,0,.26);
  }}
</style>
</head>
<body>
  <div class="grid"></div>
  <div class="beam"></div>
  <div class="badge">LOCAL AI · 1080P DEMO</div>

  <main class="content">
    <div class="brand-row">
      <div class="mark">MF</div>
      <div>
        <div class="kicker">INDUSTRIAL AI INSPECTION</div>
        <div class="kicker-sub">MFDET · TRACEABLE DEFECT PIPELINE</div>
      </div>
    </div>
    <h1>磁痕检验台</h1>
    <div class="subtitle">MFDet · 钢材表面缺陷智能检测工作台</div>
    <div class="tagline-wrap">
      <div class="bar"></div>
      <div class="tagline">
        <strong>一张图像，五阶段 Skills，两道质量门，一份可追溯的检测报告。</strong><br>
        从预处理与分类，到严重度、风险与置信度校准，让每一次判定都有来源、有证据、可复核。
      </div>
    </div>
    <div class="pills">
      <span class="pill">ResNet-50 六类缺陷</span>
      <span class="pill">CLAHE 增强</span>
      <span class="pill">严重度与风险</span>
      <span class="pill">置信度校准</span>
      <span class="pill">批量压缩包检测</span>
      <span class="pill hot">Agent Runtime · 11 Tools</span>
    </div>
    <div class="stats">
      <div class="stat"><strong>270<em> 张</em></strong><span>NEU 独立测试集</span></div>
      <div class="stat"><strong>100<em>%</em></strong><span>NEU 测试集准确率</span></div>
      <div class="stat"><strong>5+2</strong><span>Skills + 质量门</span></div>
    </div>
    <div class="footer">VUE 3 · FLASK · RESNET-50 · AGENT RUNTIME · FEISHU GATEWAY</div>
  </main>

  <section class="stack">
    <div class="window main">
      <div class="chrome"><div class="dots"><i></i><i></i><i></i></div><b>MFDet · 单图检测与证据链</b><span></span></div>
      <img src="{main_shot}" alt="MFDet 单图检测结果">
    </div>
    <div class="window secondary">
      <div class="chrome"><div class="dots"><i></i><i></i><i></i></div><b>MFDet · 批量检测与单条追溯</b><span></span></div>
      <img src="{batch_shot}" alt="MFDet 批量检测详情">
    </div>
  </section>
</body>
</html>"""


def main() -> None:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    html = build_html()
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(
            headless=True,
            args=["--no-sandbox", "--font-render-hinting=none", "--force-color-profile=srgb"],
        )
        try:
            context = browser.new_context(viewport=VIEWPORT, screen=VIEWPORT, device_scale_factor=1, locale="zh-CN")
            page = context.new_page()
            page.set_content(html, wait_until="load")
            page.wait_for_timeout(500)
            page.screenshot(path=str(COVER_PNG))
            context.close()
        finally:
            browser.close()

    with Image.open(COVER_PNG) as image:
        resized = image.convert("RGB").resize((1280, 720), Image.Resampling.LANCZOS)
        resized.save(COVER_JPG, quality=94, optimize=True, progressive=True)

    print(COVER_PNG)
    print(COVER_JPG)


if __name__ == "__main__":
    main()
