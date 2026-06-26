# -*- coding: utf-8 -*-
"""
逐笔成本视图

读取 backup 目录中最近交易日（不含今天）的各标的委托队列 CSV，
展示标的列表，点击后查看逐笔成本详情。
"""
import csv
import glob
import logging
import os
from datetime import datetime

logger = logging.getLogger(__name__)

BACKUP_DIR = r"C:\fileexportqmt\backup"

# ETF 代码到名称的映射（从持仓文件获取）
ETF_NAME_CACHE = {}


def load_etf_names():
    """从最新持仓文件加载标的名称映射"""
    pos_dir = r"C:\fileexportqmt\position"
    if not os.path.isdir(pos_dir):
        return
    files = sorted(f for f in os.listdir(pos_dir) if f.endswith("_position.csv"))
    if not files:
        return
    with open(os.path.join(pos_dir, files[-1]), "r", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        for row in reader:
            sid = row.get("SecurityID", "").strip()
            name = row.get("SecurityName", "").strip()
            # 去除 LOF/ETF 后缀
            import re
            name = re.sub(r'LOF$', '', name).strip()
            m = re.search(r'ETF', name)
            if m:
                name = name[:m.start()].strip()
            if sid:
                ETF_NAME_CACHE[sid] = name


def get_latest_backup(exclude_today=True):
    """获取最近一个备份日期（排除今天）"""
    if not os.path.isdir(BACKUP_DIR):
        return None
    today = datetime.now().strftime("%Y-%m-%d")
    dirs = sorted(d for d in os.listdir(BACKUP_DIR)
                  if os.path.isdir(os.path.join(BACKUP_DIR, d)) and d != ".ipynb_checkpoints")
    if not dirs:
        return None
    if exclude_today:
        dirs = [d for d in dirs if d != today]
    return dirs[-1] if dirs else None


def get_stock_files(date_str):
    """获取指定日期下所有数字开头的 CSV 文件"""
    dir_path = os.path.join(BACKUP_DIR, date_str)
    if not os.path.isdir(dir_path):
        return []
    files = sorted(f for f in os.listdir(dir_path)
                   if f.endswith(".csv") and f[0].isdigit())
    # 解析：{code}_order_queue.csv
    stocks = []
    for f in files:
        code = f.split("_")[0]
        full_code = code  # 可能含 .SH/.SZ 后缀
        stocks.append({
            "code": code,
            "filename": f,
            "filepath": os.path.join(dir_path, f),
        })
    return stocks


def read_order_queue(filepath):
    """读取委托队列 CSV 内容"""
    records = []
    with open(filepath, "r", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        for row in reader:
            records.append({
                "order_id": row.get("OrderID", ""),
                "sec_id": row.get("SecurityID", ""),
                "price": float(row.get("TradePrice", 0)),
                "time": row.get("TradeTime", ""),
                "volume": int(float(row.get("TradeVolume", 0))),
            })
    return records


def build_cost_list_html():
    """生成标的列表页面 HTML"""
    load_etf_names()
    date_str = get_latest_backup()
    if not date_str:
        return "<html><body><h2>未找到备份数据</h2></body></html>"

    stocks = get_stock_files(date_str)

    css = """
    <style>
        :root { --bg:#0f1117; --card-bg:#1a1d27; --border:#2a2e3b; --text:#e0e0e0; --text-dim:#888; --blue:#3b82f6; --green:#22c55e; }
        * { margin:0; padding:0; box-sizing:border-box; }
        body { font-family:-apple-system,'Segoe UI',sans-serif; background:var(--bg); color:var(--text); padding:24px; }
        .page-title { font-size:22px; font-weight:700; margin-bottom:4px; }
        .page-subtitle { color:var(--text-dim); font-size:13px; margin-bottom:24px; }
        .nav-link { display:inline-block; margin-bottom:16px; color:var(--blue); text-decoration:none; font-size:13px; }
        .nav-link:hover { text-decoration:underline; }
        .stock-grid { display:grid; grid-template-columns:repeat(auto-fill,minmax(200px,1fr)); gap:12px; }
        .stock-card { background:var(--card-bg); border:1px solid var(--border); border-radius:10px; padding:14px 16px; cursor:pointer; text-decoration:none; color:var(--text); display:block; transition:0.15s; }
        .stock-card:hover { border-color:var(--blue); transform:translateY(-2px); }
        .stock-code { font-size:12px; color:var(--text-dim); }
        .stock-name { font-size:15px; font-weight:600; margin-top:2px; }
        .data-table { width:100%; border-collapse:collapse; font-size:13px; }
        .data-table th { background:#1a1d27; color:var(--text-dim); padding:10px 12px; text-align:right; font-weight:500; border-bottom:1px solid var(--border); position:sticky; top:0; }
        .data-table th:first-child { text-align:left; }
        .data-table td { padding:8px 12px; text-align:right; border-bottom:1px solid #1a1d27; font-variant-numeric:tabular-nums; }
        .data-table td:first-child { text-align:left; }
        .data-table tr:hover { background:rgba(59,130,246,0.05); }
        .positive { color:var(--green); }
        .negative { color:#ef4444; }
        .back-link { display:inline-block; margin-bottom:16px; color:var(--blue); text-decoration:none; font-size:13px; }
        .back-link:hover { text-decoration:underline; }
        .section-title { font-size:16px; font-weight:600; margin:16px 0 12px; }
        .count-badge { font-size:12px; color:var(--text-dim); margin-left:8px; }
    </style>"""

    nav = '<a href="/" class="nav-link">← 返回首页</a>'

    # 生成标的卡片
    cards = []
    for s in stocks:
        code_key = s["code"]
        # 去掉 .SH/.SZ 后缀找名称
        name = ETF_NAME_CACHE.get(code_key, "")
        if not name:
            # 尝试去掉后缀
            clean = code_key.replace(".SH", "").replace(".SZ", "")
            name = ETF_NAME_CACHE.get(clean, "")
        display_name = f'<div class="stock-name">{name if name else code_key}</div>' if name else f'<div class="stock-name">{code_key} <span style="font-size:11px;color:var(--text-dim);">(历史)</span></div>'
        cards.append(f"""<a href="/cost-detail?date={date_str}&file={s["filename"]}" class="stock-card">
            <div class="stock-code">{s["code"]}</div>
            {display_name}
        </a>""")

    stock_grid = "\n".join(cards)

    html = f"""<!DOCTYPE html>
<html lang="zh-CN"><head><meta charset="utf-8"><title>逐笔成本</title>{css}</head><body>
{nav}
<div class="page-title">逐笔成本</div>
<div class="page-subtitle">备份日期: {date_str} | 共 {len(stocks)} 个标的</div>
<div class="stock-grid">
{stock_grid}
</div>
</body></html>"""
    return html


def build_cost_detail_html(date_str, filename):
    """生成单个标的的逐笔成本详情页面"""
    filepath = os.path.join(BACKUP_DIR, date_str, filename)
    if not os.path.exists(filepath):
        return "<html><body><h2>文件不存在</h2></body></html>"

    records = read_order_queue(filepath)
    if not records:
        return "<html><body><h2>无数据</h2></body></html>"

    # 提取标的代码
    sec_id = records[0]["sec_id"] if records else filename.split("_")[0]
    load_etf_names()
    name = ETF_NAME_CACHE.get(sec_id, "") or ETF_NAME_CACHE.get(sec_id.replace(".SH","").replace(".SZ",""), "")

    # 统计
    total_vol = sum(r["volume"] for r in records)
    total_amount = sum(r["volume"] * r["price"] for r in records)
    avg_price = total_amount / total_vol if total_vol > 0 else 0

    # 表格行（按时间降序）
    records.sort(key=lambda r: r["time"], reverse=True)
    rows = []
    for i, r in enumerate(records):
        amount = r["volume"] * r["price"]
        rows.append(f"""<tr>
            <td>{len(records)-i}</td>
            <td>{r["time"]}</td>
            <td>{r["price"]:.4f}</td>
            <td>{r["volume"]}</td>
            <td>{amount:.2f}</td>
            <td style="font-size:11px;color:var(--text-dim);">{r["order_id"]}</td>
        </tr>""")

    css = """
    <style>
        :root { --bg:#0f1117; --card-bg:#1a1d27; --border:#2a2e3b; --text:#e0e0e0; --text-dim:#888; --blue:#3b82f6; --green:#22c55e; }
        * { margin:0; padding:0; box-sizing:border-box; }
        body { font-family:-apple-system,'Segoe UI',sans-serif; background:var(--bg); color:var(--text); padding:24px; }
        .page-title { font-size:22px; font-weight:700; margin-bottom:4px; }
        .page-subtitle { color:var(--text-dim); font-size:13px; margin-bottom:24px; }
        .back-link { display:inline-block; margin-bottom:16px; color:var(--blue); text-decoration:none; font-size:13px; }
        .back-link:hover { text-decoration:underline; }
        .metrics-grid { display:grid; grid-template-columns:repeat(auto-fit,minmax(150px,1fr)); gap:12px; margin-bottom:20px; }
        .metric-card { background:var(--card-bg); border:1px solid var(--border); border-radius:10px; padding:14px; }
        .metric-label { font-size:12px; color:var(--text-dim); margin-bottom:4px; }
        .metric-value { font-size:20px; font-weight:700; color:var(--text); }
        .data-table { width:100%; border-collapse:collapse; font-size:12px; }
        .data-table th { background:#1a1d27; color:var(--text-dim); padding:8px 10px; text-align:right; font-weight:500; border-bottom:1px solid var(--border); position:sticky; top:0; }
        .data-table th:first-child { text-align:left; }
        .data-table td { padding:6px 10px; text-align:right; border-bottom:1px solid #1a1d27; }
        .data-table td:first-child { text-align:left; }
        .data-table tr:hover { background:rgba(59,130,246,0.05); }
    </style>"""

    nav = f'<a href="/cost" class="back-link">← 返回标的列表</a>'

    html = f"""<!DOCTYPE html>
<html lang="zh-CN"><head><meta charset="utf-8"><title>{name or sec_id} 逐笔成本</title>{css}</head><body>
{nav}
<div class="page-title">{name or sec_id} 逐笔成本</div>
<div class="page-subtitle">备份日期: {date_str} | {sec_id} | 共 {len(records)} 笔</div>

<div class="metrics-grid">
    <div class="metric-card"><div class="metric-label">总笔数</div><div class="metric-value">{len(records)}</div></div>
    <div class="metric-card"><div class="metric-label">总成交量</div><div class="metric-value">{total_vol:,}</div></div>
    <div class="metric-card"><div class="metric-label">总金额</div><div class="metric-value">{total_amount:,.2f}</div></div>
    <div class="metric-card"><div class="metric-label">均价</div><div class="metric-value">{avg_price:.4f}</div></div>
</div>

<div style="background:var(--card-bg);border:1px solid var(--border);border-radius:10px;padding:20px;">
<div style="overflow-x:auto;max-height:600px;overflow-y:auto;">
<table class="data-table">
    <thead><tr>
        <th>序号</th><th>时间</th><th>成交价</th><th>数量</th><th>金额</th><th>委托号</th>
    </tr></thead>
    <tbody>{"".join(rows)}</tbody>
</table></div></div>
</body></html>"""
    return html
