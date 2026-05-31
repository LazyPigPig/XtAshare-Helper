"""
截图 LazyPigQuant 所有页面
使用系统已安装的 Chrome（无需下载 Playwright Chromium）
"""
from playwright.sync_api import sync_playwright
import os

BASE = "http://127.0.0.1:9000"
OUT_DIR = r"C:\Users\Administrator\WorkBuddy\Claw\lazypigquant\screenshots"
os.makedirs(OUT_DIR, exist_ok=True)

PAGES = [
    ("/",           "01_homepage"),
    ("/stock-pnl",  "02_stock_pnl"),
    ("/position",   "03_position"),
    ("/report",     "04_report"),
    ("/flow",       "05_flow"),
]

with sync_playwright() as p:
    # 使用系统已安装的 Chrome（channel="chrome"）
    browser = p.chromium.launch(
        channel="chrome",
        headless=True,
        args=["--no-sandbox", "--disable-dev-shm-usage"]
    )
    page = browser.new_page(viewport={"width": 1440, "height": 900})
    for path, name in PAGES:
        url = BASE + path
        try:
            print(f"→ 截图: {url}")
            timeout = 60000 if path == "/report" else 20000
            page.goto(url, timeout=timeout)
            if path == "/report":
                # 等待 Chart.js 图表渲染完成
                page.wait_for_selector("canvas", timeout=30000)
                page.wait_for_timeout(2000)  # 额外等 2 秒让图表完全渲染
            else:
                page.wait_for_load_state("networkidle", timeout=15000)
            out_path = os.path.join(OUT_DIR, f"{name}.png")
            page.screenshot(path=out_path, full_page=True)
            print(f"  ✓ 保存至: {out_path}")
        except Exception as e:
            print(f"  ✗ 失败: {e}")
    browser.close()

print("\n全部完成！")
