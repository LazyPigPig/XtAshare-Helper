"""
多策略盈亏统计页面生成器
读取 multi_strategy/ 下所有 CSV 文件（date, pnl），合并时间轴，
画出各策略 PnL 曲线 + 汇总曲线。
"""

import os
import csv
from collections import OrderedDict


BASE_DIR = os.path.dirname(os.path.abspath(__file__))
MULTI_DIR = os.path.join(BASE_DIR, "multi_strategy")

# 配色方案（循环使用）
CHART_COLORS = [
    "#3b82f6",  # 蓝
    "#22c55e",  # 绿
    "#f59e0b",  # 橙
    "#ef4444",  # 红
    "#a855f7",  # 紫
    "#ec4899",  # 粉
    "#14b8a6",  # 青
    "#f97316",  # 深橙
    "#6366f1",  # 靛蓝
    "#84cc16",  # 黄绿
]


def _read_strategy_csv(filepath):
    """读取一个策略 CSV，返回 OrderedDict[date] = pnl（float）"""
    data = OrderedDict()
    try:
        with open(filepath, "r", encoding="utf-8") as f:
            reader = csv.DictReader(f)
            for row in reader:
                date_val = row.get("date", "").strip()
                pnl_val = row.get("pnl", "").strip()
                if not date_val:
                    continue
                try:
                    data[date_val] = float(pnl_val)
                except (ValueError, TypeError):
                    continue
    except Exception:
        pass
    return data


def load_all_strategies():
    """读取 multi_strategy/ 下所有 CSV，返回 {策略名: OrderedDict[date, pnl]}"""
    strategies = {}
    if not os.path.isdir(MULTI_DIR):
        return strategies

    for fname in sorted(os.listdir(MULTI_DIR)):
        if not fname.lower().endswith(".csv"):
            continue
        name = os.path.splitext(fname)[0]
        filepath = os.path.join(MULTI_DIR, fname)
        data = _read_strategy_csv(filepath)
        if data:
            strategies[name] = data

    return strategies


def build_multi_strategy_html():
    """生成多策略盈亏统计页面 HTML"""
    strategies = load_all_strategies()

    # 没有任何 CSV
    if not strategies:
        html = """<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>多策略盈亏统计 - LazyPigQuant</title>
<style>
:root {
    --bg: #0f1117; --card-bg: #1a1d27; --border: #2a2e3b;
    --text: #e0e0e0; --text-dim: #888; --blue: #3b82f6;
}
* { margin:0; padding:0; box-sizing:border-box; }
body { font-family: -apple-system, "Microsoft YaHei", sans-serif; background:var(--bg); color:var(--text); line-height:1.6; }
.container { max-width:1200px; margin:0 auto; padding:20px; }
.header { text-align:center; padding:30px 0; border-bottom:1px solid var(--border); margin-bottom:24px; }
.header h1 { font-size:28px; font-weight:700; color:#fff; margin-bottom:8px; }
.header .subtitle { font-size:14px; color:var(--text-dim); }
.empty-card { background:var(--card-bg); border:1px solid var(--border); border-radius:16px; padding:60px 40px; text-align:center; margin-top:40px; }
.empty-card .icon { font-size:64px; margin-bottom:16px; }
.empty-card p { color:var(--text-dim); font-size:16px; line-height:1.8; }
.empty-card code { background:#0f1117; padding:4px 10px; border-radius:6px; font-size:14px; }
.back-link { display:inline-block; margin-bottom:20px; color:var(--blue); text-decoration:none; font-size:14px; }
.back-link:hover { text-decoration:underline; }
.footer { text-align:center; padding:24px 0; border-top:1px solid var(--border); color:#555; font-size:13px; margin-top:32px; }
</style>
</head>
<body>
<div class="container">
    <div class="header">
        <h1>LazyPigQuant</h1>
        <div class="subtitle">多策略盈亏统计</div>
    </div>
    <a href="/" class="back-link">&#x2190; 返回首页</a>
    <div class="empty-card">
        <div class="icon">&#x1F4C2;</div>
        <p>暂无策略数据<br><br>
        请在 <code>multi_strategy/</code> 目录下放入 CSV 文件<br>
        每个文件代表一个策略，格式：<code>date,pnl</code><br>
        文件名将作为策略名称显示</p>
    </div>
    <div class="footer"><p>LazyPigQuant v1.0</p></div>
</div>
</body>
</html>"""
        return html

    # 构建统一时间轴：所有日期的并集，按日期排序
    all_dates = set()
    for data in strategies.values():
        all_dates.update(data.keys())
    sorted_dates = sorted(all_dates)

    # 对每个策略，用 NaN 填充缺失日期，然后计算累计 PnL
    import math
    series_data = {}
    cum_data = {}
    for name, data in strategies.items():
        raw = []
        for d in sorted_dates:
            raw.append(data.get(d, None))
        series_data[name] = raw
        # 累计 PnL：从第一个有效值开始累加
        cum = []
        acc = 0.0
        for v in raw:
            if v is not None:
                acc += v
            cum.append(acc if v is not None or len(cum) > 0 else None)
        cum_data[name] = cum

    # 汇总 PnL：每个日期取所有策略的 PnL 之和，然后累计
    summary_pnl = []
    summary_cum = []
    total_acc = 0.0
    for i, d in enumerate(sorted_dates):
        total = 0.0
        has_data = False
        for name in strategies:
            val = series_data[name][i]
            if val is not None:
                total += val
                has_data = True
        if has_data:
            total_acc += total
            summary_pnl.append(total)
            summary_cum.append(total_acc)
        else:
            summary_pnl.append(None)
            summary_cum.append(None)

    # 构建策略汇总表格
    summary_rows_html = ""
    for name, data in strategies.items():
        pnls = [v for v in data.values() if v is not None]
        total_pnl = sum(pnls)
        total_cls = "positive" if total_pnl >= 0 else "negative"
        last_pnl = pnls[-1] if pnls else 0
        last_cls = "positive" if last_pnl >= 0 else "negative"
        summary_rows_html += (
            '<tr>'
            '<td style="padding:10px;font-size:13px;border-bottom:1px solid var(--border);">' + name + '</td>'
            '<td style="padding:10px;font-size:13px;text-align:right;border-bottom:1px solid var(--border);">' + str(len(data)) + '</td>'
            '<td style="padding:10px;font-size:13px;text-align:right;border-bottom:1px solid var(--border);" class="' + last_cls + '">'
            + _fmt_pnl(last_pnl) + '</td>'
            '<td style="padding:10px;font-size:13px;text-align:right;border-bottom:1px solid var(--border);" class="' + total_cls + '">'
            + _fmt_pnl(total_pnl) + '</td>'
            '</tr>'
        )

    # 构建 Chart.js datasets（累计 PnL 曲线）
    datasets_js = ""
    color_idx = 0
    for name, data in strategies.items():
        color = CHART_COLORS[color_idx % len(CHART_COLORS)]
        datasets_js += (
            '{label:"' + _escape_js(name) + '",'
            'data:' + _js_array(cum_data[name]) + ','
            'borderColor:"' + color + '",'
            'backgroundColor:"' + color + '22",'
            'borderWidth:2,pointRadius:1.5,pointHoverRadius:5,'
            'tension:0.2,spanGaps:true'
            '},\n'
        )
        color_idx += 1

    # 汇总累计曲线
    datasets_js += (
        '{label:"汇总累计 PnL",'
        'data:' + _js_array(summary_cum) + ','
        'borderColor:"#ffffff",'
        'backgroundColor:"rgba(255,255,255,0.08)",'
        'borderWidth:3,pointRadius:0,pointHoverRadius:5,'
        'tension:0.2,spanGaps:true,'
        'borderDash:[6,3]'
        '},\n'
    )

    labels_js = _js_string_array(sorted_dates)

    html = """<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>多策略盈亏统计 - LazyPigQuant</title>
<script src="https://cdn.bootcdn.net/ajax/libs/Chart.js/4.4.1/chart.umd.min.js"></script>
<style>
:root {
    --bg: #0f1117; --card-bg: #1a1d27; --border: #2a2e3b;
    --text: #e0e0e0; --text-dim: #888; --green: #22c55e;
    --red: #ef4444; --blue: #3b82f6; --orange: #f59e0b;
}
* { margin:0; padding:0; box-sizing:border-box; }
body { font-family: -apple-system, "Microsoft YaHei", sans-serif; background:var(--bg); color:var(--text); line-height:1.6; }
.container { max-width:1400px; margin:0 auto; padding:20px; }
.header { text-align:center; padding:30px 0; border-bottom:1px solid var(--border); margin-bottom:24px; }
.header h1 { font-size:28px; font-weight:700; color:#fff; margin-bottom:8px; }
.header .subtitle { font-size:14px; color:var(--text-dim); }
.back-link { display:inline-block; margin-bottom:20px; color:var(--blue); text-decoration:none; font-size:14px; }
.back-link:hover { text-decoration:underline; }
.chart-card { background:var(--card-bg); border:1px solid var(--border); border-radius:16px; padding:24px 28px; margin-bottom:24px; }
.chart-card h2 { font-size:18px; margin-bottom:16px; display:flex; align-items:center; gap:8px; }
.chart-wrapper { position:relative; height:420px; }
.table-card { background:var(--card-bg); border:1px solid var(--border); border-radius:16px; padding:24px 28px; margin-bottom:24px; overflow-x:auto; }
.table-card h2 { font-size:18px; margin-bottom:16px; display:flex; align-items:center; gap:8px; }
table { width:100%; border-collapse:collapse; }
th { text-align:left; padding:10px; font-size:12px; color:var(--text-dim); border-bottom:2px solid var(--border); }
.positive { color:var(--green); }
.negative { color:var(--red); }
.footer { text-align:center; padding:24px 0; border-top:1px solid var(--border); color:#555; font-size:13px; margin-top:32px; }
</style>
</head>
<body>
<div class="container">
    <div class="header">
        <h1>LazyPigQuant</h1>
        <div class="subtitle">多策略盈亏统计（共 """ + str(len(strategies)) + """ 个策略，""" + str(len(sorted_dates)) + """ 个交易日）</div>
    </div>
    <a href="/" class="back-link">&#x2190; 返回首页</a>

    <!-- PnL 曲线图 -->
    <div class="chart-card">
        <h2>&#x1F4C8; 各策略累计 PnL 曲线</h2>
        <div class="chart-wrapper">
            <canvas id="pnlChart"></canvas>
        </div>
    </div>

    <!-- 累计 PnL 柱状图 -->
    <div class="chart-card">
        <h2>&#x1F4CA; 各策略累计 PnL 对比</h2>
        <div class="chart-wrapper" style="height:320px;">
            <canvas id="barChart"></canvas>
        </div>
    </div>

    <!-- 汇总表格 -->
    <div class="table-card">
        <h2>&#x1F4CB; 策略概要</h2>
        <table>
            <thead>
                <tr>
                    <th>策略名称</th>
                    <th style="text-align:right;">交易日数</th>
                    <th style="text-align:right;">最新日 PnL</th>
                    <th style="text-align:right;">累计 PnL</th>
                </tr>
            </thead>
            <tbody>
""" + summary_rows_html + """
            </tbody>
        </table>
    </div>

    <div class="footer"><p>LazyPigQuant v1.0</p></div>
</div>

<script>
(function() {
    var labels = """ + labels_js + """;
    var datasets = [
""" + datasets_js + """    ];

    // PnL 折线图
    new Chart(document.getElementById('pnlChart'), {
        type: 'line',
        data: { labels: labels, datasets: datasets },
        options: {
            responsive: true,
            maintainAspectRatio: false,
            interaction: { mode: 'index', intersect: false },
            plugins: {
                legend: { labels: { color: '#e0e0e0', font: { size: 12 }, usePointStyle: true, pointStyle: 'circle' } },
                tooltip: {
                    backgroundColor: '#1a1d27',
                    borderColor: '#2a2e3b',
                    borderWidth: 1,
                    titleColor: '#e0e0e0',
                    bodyColor: '#aaa',
                    callbacks: {
                        label: function(ctx) {
                            if (ctx.parsed.y === null) return null;
                            var val = ctx.parsed.y;
                            return ctx.dataset.label + ': ' + (val >= 0 ? '+' : '') + val.toFixed(2);
                        }
                    }
                }
            },
            scales: {
                x: { ticks: { color: '#888', maxTicksLimit: 20, font: { size: 11 } }, grid: { color: '#2a2e3b' } },
                y: { ticks: { color: '#888', callback: function(v) { return (v >= 0 ? '+' : '') + v.toFixed(0); } }, grid: { color: '#2a2e3b' } }
            }
        }
    });

    // 累计 PnL 柱状图
    var names = """ + _js_string_array(list(strategies.keys())) + """;
    var totals = [""" + ",".join(str(sum(v for v in data.values() if v is not None)) for data in strategies.values()) + """];
    var barColors = totals.map(function(v) { return v >= 0 ? 'rgba(34,197,94,0.7)' : 'rgba(239,68,68,0.7)'; });
    var barBorders = totals.map(function(v) { return v >= 0 ? '#22c55e' : '#ef4444'; });

    new Chart(document.getElementById('barChart'), {
        type: 'bar',
        data: {
            labels: names,
            datasets: [{
                label: '累计 PnL',
                data: totals,
                backgroundColor: barColors,
                borderColor: barBorders,
                borderWidth: 2,
                borderRadius: 6
            }]
        },
        options: {
            responsive: true,
            maintainAspectRatio: false,
            plugins: {
                legend: { display: false },
                tooltip: {
                    backgroundColor: '#1a1d27',
                    borderColor: '#2a2e3b',
                    borderWidth: 1,
                    titleColor: '#e0e0e0',
                    bodyColor: '#aaa',
                    callbacks: {
                        label: function(ctx) {
                            var val = ctx.parsed.y;
                            return '累计 PnL: ' + (val >= 0 ? '+' : '') + val.toFixed(2);
                        }
                    }
                }
            },
            scales: {
                x: { ticks: { color: '#888', font: { size: 12 } }, grid: { display: false } },
                y: { ticks: { color: '#888', callback: function(v) { return (v >= 0 ? '+' : '') + v.toFixed(0); } }, grid: { color: '#2a2e3b' } }
            }
        }
    });
})();
</script>

</body>
</html>"""
    return html


def _fmt_pnl(val):
    """格式化 PnL 数值"""
    if val is None:
        return "-"
    if val >= 0:
        return "+{:.2f}".format(val)
    else:
        return "{:.2f}".format(val)


def _js_array(values):
    """将 Python list 转为 JS 数组字面量，None → null"""
    items = []
    for v in values:
        if v is None:
            items.append("null")
        else:
            items.append("{:.4f}".format(float(v)))
    return "[" + ",".join(items) + "]"


def _js_string_array(values):
    """将 Python list 转为 JS 字符串数组"""
    return "[" + ",".join('"' + _escape_js(str(v)) + '"' for v in values) + "]"


def _escape_js(s):
    """简单转义 JS 字符串"""
    return s.replace("\\", "\\\\").replace('"', '\\"').replace("'", "\\'")
