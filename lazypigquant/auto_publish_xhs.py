"""
自动截图 + 小红书发布
每天 15:00 运行，截取所有看板页面并发布到小红书

依赖：
  - lazypigquant Flask 应用（端口 9000，需已经在运行）
  - xiaohongshu-mcp 服务（端口 18060，自动启动）
  - Playwright（使用系统 Chrome）
"""

import os
import sys
import json
import time
import socket
import subprocess
import requests
from datetime import datetime

# 内容生成器
from content_generator import build_short_content

# ============================================================
# 配置
# ============================================================
SCREENSHOT_DIR = r"C:\Users\Administrator\WorkBuddy\Claw\lazypigquant\screenshots"
MCP_URL = "http://localhost:18060/mcp"
MCP_BIN = os.path.expanduser(r"~/.local/bin/xiaohongshu-mcp")
MCP_LOG = os.path.expanduser(r"~/.xiaohongshu/mcp.log")
APP_URL = "http://127.0.0.1:9000"

PAGES = [
    ("/", "01_homepage"),
    ("/stock-pnl", "02_stock_pnl"),
    ("/position", "03_position"),
    ("/report", "04_report"),
    ("/flow", "05_flow"),
]

TAGS = ["量化交易", "A股", "量化投资", "交易看板"]


def log(msg):
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    print(f"[{now}] {msg}")


def check_port(host, port, timeout=2):
    """检查端口是否可达"""
    try:
        sock = socket.create_connection((host, port), timeout=timeout)
        sock.close()
        return True
    except (socket.timeout, ConnectionRefusedError, OSError):
        return False


def start_mcp():
    """启动 xiaohongshu-mcp 服务"""
    if check_port("localhost", 18060):
        log("MCP 服务已在运行")
        return True

    log("启动 MCP 服务...")
    os.makedirs(os.path.expanduser("~/.xiaohongshu"), exist_ok=True)
    subprocess.Popen(
        [MCP_BIN, "-port", ":18060"],
        stdout=open(MCP_LOG, "a"),
        stderr=subprocess.STDOUT,
    )
    time.sleep(3)
    if check_port("localhost", 18060):
        log("MCP 服务启动成功")
        return True
    log("MCP 服务启动失败")
    return False


def mcp_init():
    """MCP 初始化，返回 session_id"""
    r = requests.post(MCP_URL, json={
        "jsonrpc": "2.0", "id": 1, "method": "initialize",
        "params": {
            "protocolVersion": "2024-11-05",
            "capabilities": {},
            "clientInfo": {"name": "auto-publish", "version": "1.0"}
        }
    }, timeout=10)
    sid = r.headers.get("Mcp-Session-Id", "")
    if not sid:
        return None
    requests.post(MCP_URL, json={
        "jsonrpc": "2.0", "method": "notifications/initialized"
    }, headers={"Mcp-Session-Id": sid}, timeout=5)
    return sid


def mcp_call(sid, tool_name, args, timeout=180):
    """调用 MCP 工具"""
    r = requests.post(MCP_URL, json={
        "jsonrpc": "2.0", "id": 2, "method": "tools/call",
        "params": {"name": tool_name, "arguments": args}
    }, headers={"Mcp-Session-Id": sid}, timeout=timeout)
    return r.json()


def check_login(sid):
    """检查登录状态"""
    result = mcp_call(sid, "check_login_status", {}, timeout=30)
    content = result.get("result", {}).get("content", [])
    for c in content:
        if "已登录" in c.get("text", ""):
            return True
    return False


def take_screenshots():
    """截取所有看板页面"""
    from playwright.sync_api import sync_playwright

    if not check_port("127.0.0.1", 9000):
        log("错误: lazypigquant 应用未运行 (端口 9000)")
        return []

    os.makedirs(SCREENSHOT_DIR, exist_ok=True)
    screenshots = []

    with sync_playwright() as p:
        browser = p.chromium.launch(
            channel="chrome",
            headless=True,
            args=["--no-sandbox", "--disable-dev-shm-usage"]
        )
        page = browser.new_page(viewport={"width": 1440, "height": 900})

        for path, name in PAGES:
            url = APP_URL + path
            try:
                log(f"截图: {url}")
                timeout = 60000 if path == "/report" else 20000
                page.goto(url, timeout=timeout)
                if path == "/report":
                    page.wait_for_selector("canvas", timeout=30000)
                    page.wait_for_timeout(2000)
                else:
                    page.wait_for_load_state("networkidle", timeout=15000)
                out_path = os.path.join(SCREENSHOT_DIR, f"{name}.png")
                page.screenshot(path=out_path, full_page=True)
                screenshots.append(out_path)
                log(f"  已保存: {out_path}")
            except Exception as e:
                log(f"  失败: {e}")

        browser.close()

    return screenshots


def publish_to_xhs(screenshots):
    """发布到小红书"""
    if not screenshots:
        log("没有截图可发布")
        return False

    # 初始化 MCP
    sid = mcp_init()
    if not sid:
        log("MCP 初始化失败")
        return False

    # 检查登录
    if not check_login(sid):
        log("小红书未登录，请先扫码登录")
        return False
    log("登录状态正常")

    # 准备发布内容
    today = datetime.now().strftime("%m/%d")
    title = f"量化复盘 {today}"
    # 确保标题不超过 20 字
    if len(title) > 20:
        title = f"量化复盘{today[-5:]}"

    # 使用内容生成器生成丰富文案
    content = build_short_content()
    log(f"文案长度: {len(content)} 字")

    log(f"发布: {title}")
    log(f"图片数: {len(screenshots)}")

    result = mcp_call(sid, "publish_content", {
        "title": title,
        "content": content,
        "images": [s.replace("\\", "/") for s in screenshots],
        "tags": TAGS
    }, timeout=180)

    content_list = result.get("result", {}).get("content", [])
    for c in content_list:
        text = c.get("text", "")
        if "发布成功" in text or "发布完成" in text:
            log("发布成功!")
            return True
        else:
            log(f"发布结果: {text}")

    # 如果 isError
    if result.get("result", {}).get("isError"):
        log("发布失败")
        return False

    return True


def main():
    log("=" * 50)
    log("自动小红书发布任务开始")
    log("=" * 50)

    # 1. 确保 MCP 服务运行
    if not start_mcp():
        log("无法启动 MCP 服务，退出")
        sys.exit(1)

    # 2. 截图
    screenshots = take_screenshots()
    log(f"截图完成: {len(screenshots)} 张")

    # 3. 发布小红书
    if publish_to_xhs(screenshots):
        log("任务完成!")
    else:
        log("发布失败，请检查日志")
        sys.exit(1)


if __name__ == "__main__":
    main()
