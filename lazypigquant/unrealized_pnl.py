# -*- coding: utf-8 -*-
"""
未实现收益计算引擎

计算公式: 未实现收益 = 累计盈亏曲线 - 累计已实现收益曲线

数据来源:
- 累计盈亏: pnl_series.csv (由 pnl_engine.py 生成的全账户累计盈亏)
- 已实现收益: calc_realized_pnl_lifo() (LIFO 匹配的逐笔已实现盈亏)

输出:
- 未实现收益累计曲线 (Chart.js)
- 按标的汇总的未实现收益表 (从最新持仓文件读取)
"""
import csv
import logging
import os
import re

import pandas as pd

logger = logging.getLogger(__name__)

POSITION_DIR = r"C:\fileexportqmt\position"


def shorten_name(name):
    """缩短名称：去掉 LOF/ETF 后缀"""
    name = re.sub(r'LOF$', '', name).strip()
    m = re.search(r'ETF', name)
    if m:
        name = name[:m.start()].strip()
    return name


def get_latest_position_file():
    """获取最新的持仓文件路径"""
    if not os.path.isdir(POSITION_DIR):
        logger.warning(f"持仓目录不存在: {POSITION_DIR}")
        return None
    files = [f for f in os.listdir(POSITION_DIR) if f.endswith("_position.csv")]
    if not files:
        logger.warning("没有持仓文件")
        return None
    latest = sorted(files)[-1]
    return os.path.join(POSITION_DIR, latest)


def load_position_stocks():
    """从最新持仓文件读取各标的详情（用于按标的明细表）"""
    fpath = get_latest_position_file()
    if not fpath:
        return [], ""

    date_str = os.path.basename(fpath).replace("_position.csv", "")
    stocks = []

    with open(fpath, "r", encoding="utf-8-sig") as f:
        for row in csv.DictReader(f):
            try:
                cost = float(row.get("Cost", 0))
                market_value = float(row.get("MarketValue", 0))
                volume = float(row.get("VolumeTotal", 0))
            except (ValueError, TypeError):
                continue

            if volume <= 0:
                continue

            market_price = float(row.get("MarketPrice", 0))
            avg_cost = cost / volume if volume > 0 else 0
            unrealized = round(market_value - cost, 2)
            unrealized_pct = round((market_value / cost - 1) * 100, 2) if cost > 0 else 0

            try:
                sec_id = int(row.get("SecurityID", 0))
            except (ValueError, TypeError):
                sec_id = 0

            name = shorten_name(row.get("SecurityName", str(sec_id)))

            stocks.append({
                "sec_id": sec_id,
                "name": name,
                "volume": int(volume),
                "avg_cost": round(avg_cost, 4),
                "market_price": round(market_price, 4),
                "cost": round(cost, 2),
                "market_value": round(market_value, 2),
                "unrealized_pnl": unrealized,
                "unrealized_pct": unrealized_pct,
            })

    stocks.sort(key=lambda x: x["unrealized_pnl"], reverse=True)
    return stocks, date_str


def build_unrealized_curve():
    """
    构建未实现收益累计曲线

    未实现累计 = 总累计盈亏(pnl_series) - 已实现累计(LIFO)

    返回:
        chart_data: list[dict] 每笔: {"d": date_str, "total": cum_total, "realized": cum_realized, "unrealized": cum_unrealized}
        latest_unrealized: float 最新未实现收益
        stock_samples: int 持仓品种数
    """
    # 1. 读取全账户累计盈亏序列
    pnl_csv = os.path.join(os.path.dirname(os.path.abspath(__file__)), "pnl_series.csv")
    if not os.path.exists(pnl_csv):
        logger.warning("pnl_series.csv 不存在")
        return [], 0, 0

    total_df = pd.read_csv(pnl_csv)
    if "date" not in total_df.columns or "cum_pnl" not in total_df.columns:
        logger.warning("pnl_series.csv 缺少 date 或 cum_pnl 列")
        return [], 0, 0

    total_df["date"] = total_df["date"].astype(str).str.replace("-", "")
    total_dict = dict(zip(total_df["date"], total_df["cum_pnl"]))

    # 2. 获取起始 PnL 偏移量（作为累积盈亏的起始基数）
    from realized_pnl import get_start_pnl
    start_pnl = get_start_pnl()

    # 3. 获取已实现收益逐日数据
    from realized_pnl import calc_realized_pnl_lifo
    _, daily_dict, _ = calc_realized_pnl_lifo()

    # 4. 合并日期集合：包含 pnl_series 和 LIFO 中所有有交易的日期
    all_dates = set(total_dict.keys()) | set(daily_dict.keys())
    sorted_dates = sorted(all_dates)
    realized_cum = 0.0
    chart_data = []
    last_total = 0.0

    for date_str in sorted_dates:
        total_cum = total_dict.get(date_str, last_total)
        last_total = total_cum
        realized_cum += daily_dict.get(date_str, 0)

        # 累计盈亏 = 原始累计 + 起始基数
        total_with_base = total_cum + start_pnl
        unrealized_cum = round(total_with_base - realized_cum, 2)

        fmt_date = date_str[:4] + "-" + date_str[4:6] + "-" + date_str[6:]
        chart_data.append({
            "d": fmt_date,
            "total": round(total_with_base, 2),
            "realized": round(realized_cum, 2),
            "unrealized": unrealized_cum,
        })

    latest = chart_data[-1]["unrealized"] if chart_data else 0
    return chart_data, latest, len(chart_data)


def build_unrealized_pnl_html():
    """
    生成未实现收益 HTML 页面
    """
    chart_data, latest_unrealized, total_days = build_unrealized_curve()
    stocks, date_str = load_position_stocks()

    def fmt_money(v):
        return f"{v:+,.2f}"

    def fmt_int(v):
        return f"{v:,}"

    # CSS
    css = """
    <style>
        :root {
            --bg: #0f1117; --card-bg: #1a1d27; --border: #2a2e3b;
            --text: #e0e0e0; --text-dim: #888;
            --green: #22c55e; --red: #ef4444; --blue: #3b82f6; --orange: #f59e0b;
        }
        * { margin: 0; padding: 0; box-sizing: border-box; }
        body { font-family: -apple-system, 'Segoe UI', sans-serif; background: var(--bg); color: var(--text); padding: 24px; }
        .page-title { font-size: 22px; font-weight: 700; margin-bottom: 4px; }
        .page-subtitle { color: var(--text-dim); font-size: 13px; margin-bottom: 24px; }
        .metrics-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(180px, 1fr)); gap: 16px; margin-bottom: 24px; }
        .metric-card { background: var(--card-bg); border: 1px solid var(--border); border-radius: 10px; padding: 16px; }
        .metric-label { font-size: 12px; color: var(--text-dim); margin-bottom: 6px; }
        .metric-value { font-size: 24px; font-weight: 700; }
        .positive { color: var(--green); }
        .negative { color: var(--red); }
        .neutral { color: var(--blue); }
        .section-title { font-size: 16px; font-weight: 600; margin: 24px 0 12px; }
        .data-table { width: 100%; border-collapse: collapse; font-size: 13px; }
        .data-table th { background: #1a1d27; color: var(--text-dim); padding: 10px 12px; text-align: right; font-weight: 500; border-bottom: 1px solid var(--border); position: sticky; top: 0; }
        .data-table th:first-child { text-align: left; }
        .data-table td { padding: 8px 12px; text-align: right; border-bottom: 1px solid #1a1d27; }
        .data-table td:first-child { text-align: left; }
        .data-table tr:hover { background: rgba(59,130,246,0.05); }
        .nav-link { display: inline-block; margin-bottom: 16px; color: var(--blue); text-decoration: none; font-size: 13px; }
        .nav-link:hover { text-decoration: underline; }
    </style>"""

    # 导航
    nav = '<a href="/" class="nav-link">← 返回首页</a>'

    # 标题
    title = '<div class="page-title">未实现收益</div>'
    subtitle = f'<div class="page-subtitle">基于全账户累计盈亏扣除已实现收益后的浮动盈亏 | 最新持仓 {date_str}</div>'

    # 汇总指标
    total_cum = chart_data[-1]["total"] if chart_data else 0
    realized_cum = chart_data[-1]["realized"] if chart_data else 0
    pnl_class = "positive" if latest_unrealized >= 0 else "negative"
    total_cls = "positive" if total_cum >= 0 else "negative"
    realized_cls = "positive" if realized_cum >= 0 else "negative"
    metrics = f"""
    <div class="metrics-grid">
        <div class="metric-card">
            <div class="metric-label">未实现收益</div>
            <div class="metric-value {pnl_class}">{fmt_money(latest_unrealized)}</div>
        </div>
        <div class="metric-card">
            <div class="metric-label">累计盈亏</div>
            <div class="metric-value {total_cls}">{fmt_money(total_cum)}</div>
        </div>
        <div class="metric-card">
            <div class="metric-label">累计已实现盈亏</div>
            <div class="metric-value {realized_cls}">{fmt_money(realized_cum)}</div>
        </div>
        <div class="metric-card">
            <div class="metric-label">交易天数</div>
            <div class="metric-value neutral">{total_days}</div>
        </div>
    </div>"""

    # Chart.js 累计未实现收益曲线 + 总累计/已实现对比
    chart_labels = [d["d"] for d in chart_data]
    unrealized_series = [d["unrealized"] for d in chart_data]
    total_series = [d["total"] for d in chart_data]
    realized_series = [d["realized"] for d in chart_data]

    chart_html = f"""
    <div style="background: var(--card-bg); border: 1px solid var(--border); border-radius: 10px; padding: 20px; margin-bottom: 24px;">
        <div class="section-title">未实现收益曲线</div>
        <canvas id="unrealizedChart" height="80"></canvas>
    </div>

    <script src="https://cdn.jsdelivr.net/npm/chart.js@4"></script>
    <script>
    const ctx = document.getElementById('unrealizedChart').getContext('2d');
    new Chart(ctx, {{
        type: 'line',
        data: {{
            labels: {chart_labels},
            datasets: [
                {{
                    label: '累计总盈亏',
                    data: {total_series},
                    borderColor: '#3b82f6',
                    backgroundColor: 'rgba(59,130,246,0.05)',
                    fill: false,
                    tension: 0.3,
                    pointRadius: 0,
                    borderWidth: 1.5,
                    borderDash: [5, 5],
                }},
                {{
                    label: '已实现收益',
                    data: {realized_series},
                    borderColor: '#22c55e',
                    backgroundColor: 'rgba(34,197,94,0.05)',
                    fill: false,
                    tension: 0.3,
                    pointRadius: 0,
                    borderWidth: 1.5,
                    borderDash: [3, 3],
                }},
                {{
                    label: '未实现收益',
                    data: {unrealized_series},
                    borderColor: '#f59e0b',
                    backgroundColor: 'rgba(245,158,11,0.1)',
                    fill: true,
                    tension: 0.3,
                    pointRadius: 0,
                    borderWidth: 2,
                }},
            ]
        }},
        options: {{
            responsive: true,
            plugins: {{ legend: {{ labels: {{ color: '#888', boxWidth: 12, padding: 8, font: {{ size: 11 }} }} }} }},
            scales: {{
                x: {{ ticks: {{ color: '#888', maxTicksLimit: 20 }}, grid: {{ color: 'rgba(255,255,255,0.05)' }} }},
                y: {{ ticks: {{ color: '#888', callback: function(v) {{ return v.toLocaleString(); }} }}, grid: {{ color: 'rgba(255,255,255,0.05)' }} }}
            }}
        }}
    }});
    </script>"""

    # 标的明细表
    table_rows = []
    for s in stocks:
        pnl_cls = "positive" if s["unrealized_pnl"] >= 0 else "negative"
        pct_cls = "positive" if s["unrealized_pct"] >= 0 else "negative"
        table_rows.append(f"""<tr>
            <td>{s["name"]}</td>
            <td>{s["sec_id"]}</td>
            <td>{fmt_int(s["volume"])}</td>
            <td>{fmt_money(s["avg_cost"])}</td>
            <td>{fmt_money(s["market_price"])}</td>
            <td>{fmt_money(s["cost"])}</td>
            <td>{fmt_money(s["market_value"])}</td>
            <td class="{pnl_cls}">{fmt_money(s["unrealized_pnl"])}</td>
            <td class="{pct_cls}">{s["unrealized_pct"]:+.2f}%</td>
        </tr>""")

    table = f"""
    <div class="section-title">按标的明细</div>
    <div style="overflow-x: auto; max-height: 600px; overflow-y: auto;">
    <table class="data-table">
        <thead><tr>
            <th>名称</th><th>代码</th><th>持仓量</th><th>均价</th><th>市价</th>
            <th>成本</th><th>市值</th><th>未实现盈亏</th><th>收益率</th>
        </tr></thead>
        <tbody>{"".join(table_rows)}</tbody>
    </table></div>"""

    html = f"""<!DOCTYPE html>
<html lang="zh-CN"><head><meta charset="utf-8">
<title>未实现收益</title>
{css}</head><body>
{nav}{title}{subtitle}{metrics}

{chart_html}

<div style="background: var(--card-bg); border: 1px solid var(--border); border-radius: 10px; padding: 20px;">
{table}
</div>
</body></html>"""
    return html


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    html = build_unrealized_pnl_html()
    output_path = os.path.join(os.path.dirname(__file__), "unrealized_pnl.html")
    with open(output_path, "w", encoding="utf-8") as f:
        f.write(html)
    print(f"已生成: {output_path}")
