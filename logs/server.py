# 日志 Web 服务
# 路径: Claw/logs/server.py
# 端口: 9000
# 功能: 渲染 logs/daily/ 下的 Markdown 日志文件，支持日期导航


import os
import glob
from datetime import datetime, timedelta
from flask import Flask, render_template_string, abort, redirect, url_for
import markdown2

app = Flask(__name__)

LOGS_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "daily")

HTML_TEMPLATE = """<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>每日日志 - {{ date }}</title>
<style>
  * { box-sizing: border-box; margin: 0; padding: 0; }
  body {
    font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", "PingFang SC", "Hiragino Sans GB", "Microsoft YaHei", sans-serif;
    background: #f5f6f7;
    color: #333;
    min-height: 100vh;
  }
  .header {
    background: #1a1a2e;
    color: #fff;
    padding: 18px 0;
    text-align: center;
    box-shadow: 0 2px 8px rgba(0,0,0,0.3);
  }
  .header h1 {
    font-size: 1.4rem;
    font-weight: 600;
    letter-spacing: 2px;
  }
  .nav-bar {
    display: flex;
    align-items: center;
    justify-content: center;
    gap: 16px;
    padding: 14px 20px;
    background: #fff;
    border-bottom: 1px solid #e0e0e0;
    flex-wrap: wrap;
  }
  .nav-bar a {
    text-decoration: none;
    color: #1a73e8;
    font-size: 0.9rem;
    padding: 6px 14px;
    border-radius: 6px;
    border: 1px solid #d0e4ff;
    transition: background 0.15s;
  }
  .nav-bar a:hover { background: #e8f0fe; }
  .nav-bar a.disabled {
    color: #bbb;
    border-color: #eee;
    pointer-events: none;
  }
  .nav-bar .current-date {
    font-weight: 700;
    font-size: 1.1rem;
    color: #1a1a2e;
    padding: 6px 20px;
    background: #f0f4ff;
    border-radius: 8px;
    border: 1px solid #c5d4f5;
  }
  .date-list {
    display: flex;
    gap: 8px;
    flex-wrap: wrap;
    justify-content: center;
    padding: 0 20px;
  }
  .date-list a {
    font-size: 0.82rem;
    padding: 4px 10px;
    border-radius: 4px;
    border: 1px solid #d0e4ff;
    color: #1a73e8;
    text-decoration: none;
    transition: background 0.15s;
  }
  .date-list a:hover { background: #e8f0fe; }
  .date-list a.active {
    background: #1a73e8;
    color: #fff;
    border-color: #1a73e8;
  }
  .container {
    max-width: 860px;
    margin: 30px auto;
    padding: 0 20px 60px;
  }
  .log-card {
    background: #fff;
    border-radius: 12px;
    box-shadow: 0 2px 12px rgba(0,0,0,0.07);
    padding: 36px 44px;
  }
  .empty-state {
    text-align: center;
    color: #999;
    padding: 80px 0;
    font-size: 1.1rem;
  }
  .empty-state .hint {
    margin-top: 12px;
    font-size: 0.85rem;
    color: #bbb;
  }

  /* Markdown 内容样式 */
  .log-content h1 { font-size: 1.6rem; margin: 0 0 20px; color: #1a1a2e; border-bottom: 2px solid #e8f0fe; padding-bottom: 10px; }
  .log-content h2 { font-size: 1.2rem; margin: 28px 0 12px; color: #1a1a2e; }
  .log-content h3 { font-size: 1rem; margin: 20px 0 8px; color: #444; }
  .log-content p { line-height: 1.8; margin-bottom: 12px; color: #444; }
  .log-content ul, .log-content ol { padding-left: 22px; margin-bottom: 12px; }
  .log-content li { line-height: 1.8; color: #444; margin-bottom: 4px; }
  .log-content strong { color: #1a1a2e; }
  .log-content code {
    background: #f4f6f9;
    padding: 2px 6px;
    border-radius: 4px;
    font-size: 0.88em;
    font-family: "Consolas", "Monaco", monospace;
    color: #c7254e;
  }
  .log-content pre {
    background: #f4f6f9;
    padding: 16px;
    border-radius: 8px;
    overflow-x: auto;
    margin-bottom: 16px;
  }
  .log-content pre code { background: none; padding: 0; color: #333; }
  .log-content blockquote {
    border-left: 4px solid #1a73e8;
    padding: 8px 16px;
    margin: 12px 0;
    background: #f0f4ff;
    border-radius: 0 6px 6px 0;
    color: #555;
  }
  .log-content hr { border: none; border-top: 1px solid #eee; margin: 24px 0; }
  .log-content table {
    width: 100%;
    border-collapse: collapse;
    margin-bottom: 20px;
    font-size: 0.92rem;
  }
  .log-content th {
    background: #1a1a2e;
    color: #fff;
    padding: 10px 14px;
    text-align: left;
    font-weight: 600;
  }
  .log-content td {
    padding: 9px 14px;
    border-bottom: 1px solid #eee;
    color: #444;
  }
  .log-content tr:nth-child(even) td { background: #f9fafc; }
  .log-content tr:hover td { background: #f0f4ff; }

  /* 数字颜色（正负） */
  .log-content td.positive { color: #d32f2f; font-weight: 600; }
  .log-content td.negative { color: #388e3c; font-weight: 600; }
</style>
</head>
<body>

<div class="header">
  <h1>📋 每日日志</h1>
</div>

<div class="nav-bar">
  <a href="{{ prev_url }}" class="{{ 'disabled' if not prev_url else '' }}">← 前一天</a>
  <span class="current-date">{{ date }}</span>
  <a href="{{ next_url }}" class="{{ 'disabled' if not next_url else '' }}">后一天 →</a>
</div>

{% if all_dates %}
<div class="nav-bar" style="padding-top: 8px; padding-bottom: 12px; border-bottom: 1px solid #e0e0e0;">
  <div class="date-list">
    {% for d in all_dates %}
      <a href="/log/{{ d }}" class="{{ 'active' if d == date else '' }}">{{ d }}</a>
    {% endfor %}
  </div>
</div>
{% endif %}

<div class="container">
  <div class="log-card">
    {% if content %}
      <div class="log-content">{{ content | safe }}</div>
    {% else %}
      <div class="empty-state">
        <div>📭 今天还没有日志</div>
        <div class="hint">每天 22:00 自动生成，或手动触发生成</div>
      </div>
    {% endif %}
  </div>
</div>

</body>
</html>
"""

def get_all_dates():
    """获取所有已有日志的日期列表（降序）"""
    files = glob.glob(os.path.join(LOGS_DIR, "*.md"))
    dates = []
    for f in files:
        name = os.path.splitext(os.path.basename(f))[0]
        try:
            datetime.strptime(name, "%Y-%m-%d")
            dates.append(name)
        except ValueError:
            pass
    return sorted(dates, reverse=True)


def render_log(date_str):
    """读取并渲染指定日期的 Markdown 日志"""
    path = os.path.join(LOGS_DIR, f"{date_str}.md")
    if not os.path.exists(path):
        return None
    with open(path, encoding="utf-8") as f:
        raw = f.read()
    html = markdown2.markdown(raw, extras=["tables", "fenced-code-blocks", "strike", "task_list"])
    return html


def build_response(date_str):
    all_dates = get_all_dates()
    content = render_log(date_str)

    # 计算前后日期
    try:
        dt = datetime.strptime(date_str, "%Y-%m-%d")
    except ValueError:
        abort(404)

    prev_dt = dt - timedelta(days=1)
    next_dt = dt + timedelta(days=1)
    today = datetime.now().date()

    prev_str = prev_dt.strftime("%Y-%m-%d")
    next_str = next_dt.strftime("%Y-%m-%d")

    # 只有存在日志文件时才显示链接
    prev_url = f"/log/{prev_str}" if prev_str in all_dates else None
    next_url = f"/log/{next_str}" if next_str in all_dates else None

    return render_template_string(
        HTML_TEMPLATE,
        date=date_str,
        content=content,
        all_dates=all_dates,
        prev_url=prev_url,
        next_url=next_url,
    )


@app.route("/")
def index():
    """重定向到最新日志，或今天"""
    dates = get_all_dates()
    if dates:
        return redirect(f"/log/{dates[0]}")
    today = datetime.now().strftime("%Y-%m-%d")
    return redirect(f"/log/{today}")


@app.route("/log/<date_str>")
def log_view(date_str):
    try:
        datetime.strptime(date_str, "%Y-%m-%d")
    except ValueError:
        abort(404)
    return build_response(date_str)


if __name__ == "__main__":
    print(f"日志目录: {LOGS_DIR}")
    print(f"启动 Web 服务: http://0.0.0.0:9000")
    app.run(host="0.0.0.0", port=9000, debug=False)
