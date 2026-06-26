"""
lazypigquant - 收益曲线可视化报告
基于 PnL 序列生成完整的 HTML 可视化报告。
包含：累计收益曲线、每日PnL柱状图、回撤曲线、月度收益热力图、关键指标卡片
"""

import os
import sys
from datetime import datetime

import pandas as pd
import numpy as np


# ============================================================
# 指标计算
# ============================================================
def calc_metrics(df):
    """从净值序列计算关键绩效指标"""
    if len(df) < 2:
        return {}

    returns = df['daily_return'].dropna() / 100  # 转为小数

    total_days = len(df)
    start_date = df['date'].iloc[0]
    end_date = df['date'].iloc[-1]

    # 年化（按交易日约242天）
    annual_factor = 242 / total_days

    # 总收益率 & 年化收益率
    total_return = df['return_pct'].iloc[-1]
    annual_return = (1 + total_return / 100) ** annual_factor - 1
    annual_return_pct = annual_return * 100

    # 日收益率统计
    mean_daily = returns.mean()
    std_daily = returns.std()
    sharpe = (mean_daily / std_daily) * np.sqrt(242) if std_daily > 0 else 0

    # 最大回撤
    max_drawdown = df['drawdown'].min()

    # 卡玛比率
    calmar = abs(annual_return_pct / max_drawdown) if abs(max_drawdown) > 0.001 else 0

    # 胜率
    win_days = (returns > 0).sum()
    win_rate = win_days / len(returns) * 100

    # 盈亏比
    avg_win = returns[returns > 0].mean() if win_days > 0 else 0
    avg_loss = abs(returns[returns <= 0].mean()) if (returns <= 0).sum() > 0 else 1
    profit_loss_ratio = avg_win / avg_loss if avg_loss > 0 else float('inf')

    # 最大单日盈利/亏损
    best_day = df['total_pnl'].max()
    worst_day = df['total_pnl'].min()

    # 累计PnL
    cum_pnl = df['cum_pnl'].iloc[-1]

    # 月度收益
    df_copy = df.copy()
    df_copy['month'] = df_copy['date'].str[:7]
    monthly = df_copy.groupby('month')['total_pnl'].sum()

    return {
        'total_days': total_days,
        'start_date': start_date,
        'end_date': end_date,
        'total_return': round(total_return, 2),
        'annual_return': round(annual_return_pct, 2),
        'sharpe': round(sharpe, 3),
        'max_drawdown': round(max_drawdown, 2),
        'calmar': round(calmar, 3),
        'win_rate': round(win_rate, 1),
        'profit_loss_ratio': round(profit_loss_ratio, 2),
        'best_day': round(best_day, 0),
        'worst_day': round(worst_day, 0),
        'cum_pnl': round(cum_pnl, 0),
        'monthly': monthly.to_dict(),
    }


def build_monthly_heatmap_data(df):
    """构建月度收益热力图数据"""
    df_copy = df.copy()
    df_copy['date_dt'] = pd.to_datetime(df_copy['date'])
    df_copy['year'] = df_copy['date_dt'].dt.year.astype(str)
    df_copy['month'] = df_copy['date_dt'].dt.month
    month_map = {1:'Jan',2:'Feb',3:'Mar',4:'Apr',5:'May',6:'Jun',
                 7:'Jul',8:'Aug',9:'Sep',10:'Oct',11:'Nov',12:'Dec'}
    df_copy['month_name'] = df_copy['month'].map(month_map)

    monthly = df_copy.groupby(['year', 'month'])['total_pnl'].sum().reset_index()

    return monthly


# ============================================================
# HTML 报告生成
# ============================================================
def generate_html_report(pnl_df, output_path):
    """生成完整 HTML 可视化报告"""
    metrics = calc_metrics(pnl_df)

    # 读取起始 PnL 偏移量
    import json, os
    cfg_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "selective_config.json")
    start_pnl = 0
    try:
        with open(cfg_path, "r", encoding="utf-8") as f:
            raw = json.load(f)
            start_pnl = float(raw.get("_start_pnl", 0))
    except Exception:
        pass

    # 应用到累计盈亏指标
    if start_pnl != 0:
        metrics['cum_pnl'] = metrics.get('cum_pnl', 0) + start_pnl

    heatmap_df = build_monthly_heatmap_data(pnl_df)

    # 准备图表数据（累计盈亏 + 起始基数）
    dates = pnl_df['date'].tolist()
    cum_pnl = [round(x + start_pnl, 2) for x in pnl_df['cum_pnl'].tolist()]
    daily_pnl = [round(x, 0) for x in pnl_df['total_pnl'].tolist()]
    drawdowns = [round(x, 2) for x in pnl_df['drawdown'].tolist()]
    returns = [round(x, 4) for x in pnl_df['return_pct'].tolist()]

    # 净值序列（归一化为净值比率，初始值=1）
    initial_net = pnl_df['net_value'].iloc[0] if not pnl_df.empty else 1
    net_values = [round((x + start_pnl) / initial_net, 3) for x in pnl_df['net_value'].tolist()]

    # 月度热力图数据
    years = sorted(heatmap_df['year'].unique())
    months = list(range(1, 13))
    month_names = ['1月','2月','3月','4月','5月','6月','7月','8月','9月','10月','11月','12月']

    hm_data = {}
    for _, row in heatmap_df.iterrows():
        y, m = str(row['year']), int(row['month'])
        if y not in hm_data:
            hm_data[y] = {}
        hm_data[y][m] = round(float(row['total_pnl']), 0)

    html = f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>LazyPigQuant - 收益曲线报告</title>
<script src="https://cdn.jsdelivr.net/npm/chart.js@4.4.7/dist/chart.umd.min.js"></script>
<style>
:root {{
    --bg: #0f1117;
    --card-bg: #1a1d27;
    --border: #2a2e3b;
    --text: #e0e0e0;
    --text-dim: #888;
    --red: #ef4444;
    --green: #22c55e;
    --blue: #3b82f6;
    --orange: #f59e0b;
    --purple: #a855f7;
}}
* {{ margin:0; padding:0; box-sizing:border-box; }}
body {{ font-family: -apple-system, "Microsoft YaHei", sans-serif; background: var(--bg); color: var(--text); line-height:1.6; }}
.container {{ max-width:1400px; margin:0 auto; padding:20px; }}

/* 标题区 */
.header {{ text-align:center; padding:30px 0; border-bottom:1px solid var(--border); margin-bottom:24px; }}
.header h1 {{ font-size:28px; font-weight:700; letter-spacing:1px; color:#fff; margin-bottom:8px; }}
.header .subtitle {{ font-size:14px; color:var(--text-dim); }}
.header .update-time {{ font-size:12px; color:#555; margin-top:6px; }}

/* 指标卡片 */
.metrics-grid {{ display:grid; grid-template-columns:repeat(auto-fit,minmax(180px,1fr)); gap:16px; margin-bottom:24px; }}
.metric-card {{ background:var(--card-bg); border:1px solid var(--border); border-radius:12px; padding:18px 20px; text-align:center; transition: transform 0.2s; }}
.metric-card:hover {{ transform:translateY(-2px); border-color:#444; }}
.metric-label {{ font-size:12px; color:var(--text-dim); margin-bottom:6px; text-transform:uppercase; letter-spacing:0.5px; }}
.metric-value {{ font-size:26px; font-weight:700; }}
.positive {{ color:var(--green); }}
.negative {{ color:var(--red); }}
.neutral {{ color:var(--blue); }}

/* 图表区 */
.chart-grid {{ display:grid; grid-template-columns:1fr 1fr; gap:20px; margin-bottom:24px; }}
.chart-card {{ background:var(--card-bg); border:1px solid var(--border); border-radius:12px; padding:20px; }}
.chart-full {{ grid-column:1/-1; }}
.chart-title {{ font-size:16px; font-weight:600; margin-bottom:16px; padding-bottom:10px; border-bottom:1px solid var(--border); display:flex; align-items:center; justify-content:space-between; }}
.chart-title span {{ color:var(--text-dim); font-size:13px; font-weight:400; }}
.chart-container {{ position:relative; height:320px; }}
.chart-container.tall {{ height:400px; }}

/* 热力图 */
.heatmap-wrapper {{ overflow-x:auto; }}
.heatmap-table {{ width:100%; border-collapse:collapse; min-width:500px; }}
.heatmap-table th, .heatmap-table td {{ padding:10px 14px; text-align:center; border:1px solid var(--border); font-size:14px; }}
.heatmap-table th {{ background:#161922; color:var(--text-dim); font-weight:600; }}
.hm-cell {{ font-weight:700; cursor:default; transition:opacity 0.15s; border-radius:4px; padding:8px 12px !important; }}
.hm-cell:hover {{ opacity:0.8; }}
.hm-empty {{ color:#333; }}

/* 底部信息 */
.footer {{ text-align:center; padding:24px 0; border-top:1px solid var(--border); color:#555; font-size:13px; }}

@media(max-width:900px){{ .chart-grid{{grid-template-columns:1fr;}} .metrics-grid{{grid-template-columns:repeat(2,1fr);}} }}
</style>
</head>
<body>
<div class="container">
<a href="/" style="display:inline-block;margin-bottom:16px;color:#3b82f6;text-decoration:none;font-size:13px;position:relative;z-index:10;">← 返回首页</a>
<!-- ========== 标题 ========== -->
<div class="header">
<h1> LazyPigQuant </h1>
<div class="subtitle">策略实盘收益分析</div>
<div class="update-time">更新时间：{datetime.now().strftime('%Y-%m-%d %H:%M')}</div>
</div>

<!-- ========== 指标卡片 ========== -->
<div class="metrics-grid">
<div class="metric-card"><div class="metric-label">累计盈亏</div><div class="metric-value {'positive' if metrics.get('cum_pnl',0)>=0 else 'negative'}">{metrics.get('cum_pnl',0):,.0f}</div></div>
<div class="metric-card"><div class="metric-label">总收益率</div><div class="metric-value {'positive' if metrics.get('total_return',0)>=0 else 'negative'}">{metrics.get('total_return',0):.2f}%</div></div>
<div class="metric-card"><div class="metric-label">年化收益</div><div class="metric-value {'positive' if metrics.get('annual_return',0)>=0 else 'negative'}">{metrics.get('annual_return',0):.2f}%</div></div>
<div class="metric-card"><div class="metric-label">夏普比率</div><div class="metric-value neutral">{metrics.get('sharpe',0)}</div></div>
<div class="metric-card"><div class="metric-label">最大回撤</div><div class="metric-value negative">{metrics.get('max_drawdown',0):.2f}%</div></div>
<div class="metric-card"><div class="metric-label">卡玛比率</div><div class="metric-value neutral">{metrics.get('calmar',0)}</div></div>
<div class="metric-card"><div class="metric-label">胜率</div><div class="metric-value {'positive' if metrics.get('win_rate',0)>=50 else 'negative'}">{metrics.get('win_rate',0):.1f}%</div></div>
<div class="metric-card"><div class="metric-label">盈亏比</div><div class="metric-value neutral">{metrics.get('profit_loss_ratio',0):.2f}</div></div>
<div class="metric-card"><div class="metric-label">最大单日盈利</div><div class="metric-value positive">+{metrics.get('best_day',0):,.0f}</div></div>
<div class="metric-card"><div class="metric-label">最大单日亏损</div><div class="metric-value negative">{metrics.get('worst_day',0):,.0f}</div></div>
<div class="metric-card"><div class="metric-label">交易日数</div><div class="metric-value neutral">{metrics.get('total_days',0)} 天</div></div>
<div class="metric-card"><div class="metric-label">区间</div><div style="font-size:14px;color:var(--text-dim);padding-top:8px;">{metrics.get('start_date','')} ~ {metrics.get('end_date','')}</div></div>
</div>

<!-- ========== 图表区域 ========== -->

<!-- 累计收益曲线 + 回撤 -->
<div class="chart-grid">
<div class="chart-card chart-full">
<div class="chart-title">累计盈亏曲线 <span>（单位：元）</span></div>
<div class="chart-container tall"><canvas id="cumChart"></canvas></div>
</div>

<div class="chart-card chart-full">
<div class="chart-title">净值曲线 <span>（初始值 = 1.000）</span></div>
<div class="chart-container tall"><canvas id="nvChart"></canvas></div>
</div>

<div class="chart-card chart-full">
<div class="chart-title">回撤曲线 <span>（单位：%）</span></div>
<div class="chart-container tall"><canvas id="ddChart"></canvas></div>
</div>

<div class="chart-card">
<div class="chart-title">每日盈亏柱状图 <span>（单位：元）</span></div>
<div class="chart-container"><canvas id="dailyBarChart"></canvas></div>
</div>

<div class="chart-card">
<div class="chart-title">月度累计盈亏 <span>（单位：元）</span></div>
<div class="chart-container"><canvas id="monthlyBarChart"></canvas></div>
</div>

<div class="chart-card chart-full">
<div class="chart-title">月度收益热力图 <span>（单位：元）</span></div>
<div class="heatmap-wrapper">
<table class="heatmap-table">
<tr><th>月份\\年份</th>{''.join(f'<th>{y}</th>' for y in years)}</tr>
"""
    # 热力图行
    for mi, mn in enumerate(month_names):
        m_num = mi + 1
        html += f"<tr><th>{mn}</th>"
        for y in years:
            val = hm_data.get(y, {}).get(m_num)
            if val is None:
                html += f'<td class="hm-empty">-</td>'
            elif val >= 0:
                intensity = min(abs(val) / 15000, 1)
                r = int(34 + (255-34)*intensity)
                g = int(197 - 197*intensity)
                b = int(94 - 94*intensity)
                html += f'<td class="hm-cell" style="background:rgba({r},{g},{b},0.75);color:white;">{val:+.0f}</td>'
            else:
                intensity = min(abs(val) / 20000, 1)
                r = int(239 - 239*intensity)
                g = int(68 + (200-68)*intensity)
                b = int(68 + (100-68)*intensity)
                html += f'<td class="hm-cell" style="background:rgba({r},{g},{b},0.75);color:white;">{val:+.0f}</td>'
        html += "</tr>\n"
    html += "</table></div>\n</div>\n</div>"

    # 底部
    html += f"""
<div class="footer">
<p>LazyPigQuant v1.0 | 数据来源 QMT 实盘导出 | position + trades → PnL 计算</p>
<p>算法参考 dailypnl.pyw · HoldPNL + TradePNL + 手续费 · 初始资金 ¥500,000</p>
</div>
</div>

<!-- ========== Chart.js 绘图脚本 ========== -->
<script>
const dates = {dates};
const cumPnL = {cum_pnl};
const dailyPnL = {daily_pnl};
const drawdowns = {drawdowns};
const netValues = {net_values};

// 通用配色
const RED = '#ef4444';
const GREEN = '#22c55e';
const BLUE = '#3b82f6';
const ORANGE = '#f59e0b';
const GRID_COLOR = '#2a2e3b';
const TEXT_COLOR = '#888';

function barColor(val) {{ return val >= 0 ? GREEN : RED; }}

// ---- 累计盈亏曲线 ----
new Chart(document.getElementById('cumChart'), {{
    type:'line',
    data:{{
        labels: dates,
        datasets:[{{
            label:'累计盈亏',
            data:cumPnL,
            borderColor:BLUE,
            backgroundColor:'rgba(59,130,246,0.08)',
            fill:true,
            tension:0.3,
            pointRadius:0,
            pointHoverRadius:4,
            borderWidth:2,
        }}]
    }},
    options:{{
        responsive:true,maintainAspectRatio:false,
        interaction:{{mode:'index',intersect:false}},
        plugins:{{legend:{{display:false}}}},
        scales:{{
            x:{{grid:{{color:GRID_COLOR}},ticks:{{color:TEXT_COLOR,maxTicksLimit:20,maxRotation:45}}}},
            y:{{grid:{{color:GRID_COLOR}},ticks:{{color:TEXT_COLOR,callback:v=>v.toLocaleString()+' 元'}}}}
        }},
    }}
}});

// ---- 净值曲线 ----
new Chart(document.getElementById('nvChart'), {{
    type:'line',
    data:{{
        labels: dates,
        datasets:[{{
            label:'净值',
            data:netValues,
            borderColor:'#22c55e',
            backgroundColor:'rgba(34,197,94,0.08)',
            fill:true,
            tension:0.3,
            pointRadius:0,
            pointHoverRadius:4,
            borderWidth:2,
        }}]
    }},
    options:{{
        responsive:true,maintainAspectRatio:false,
        interaction:{{mode:'index',intersect:false}},
        plugins:{{legend:{{display:false}}}},
        scales:{{
            x:{{grid:{{color:GRID_COLOR}},ticks:{{color:TEXT_COLOR,maxTicksLimit:20,maxRotation:45}}}},
            y:{{grid:{{color:GRID_COLOR}},ticks:{{color:TEXT_COLOR,callback:v=>v.toFixed(3)}}}}
        }},
    }}
}});

// ---- 回撤曲线 ----
new Chart(document.getElementById('ddChart'), {{
    type:'line',
    data:{{
        labels: dates,
        datasets:[{{
            label:'回撤(%)',
            data:drawdowns,
            borderColor:RED,
            backgroundColor:'rgba(239,68,68,0.15)',
            fill:true,
            tension:0.3,
            pointRadius:0,
            pointHoverRadius:4,
            borderWidth:1.5,
        }}]
    }},
    options:{{
        responsive:true,maintainAspectRatio:false,
        interaction:{{mode:'index',intersect:false}},
        plugins:{{legend:{{display:false}}}},
        scales:{{
            x:{{grid:{{color:GRID_COLOR}},ticks:{{color:TEXT_COLOR,maxTicksLimit:20,maxRotation:45}}}},
            y:{{grid:{{color:GRID_COLOR}},ticks:{{color:TEXT_COLOR,callback:v=>v.toFixed(2)+'%'}}}}
        }},
    }}
}});

// ---- 每日PnL柱状图 ----
new Chart(document.getElementById('dailyBarChart'), {{
    type:'bar',
    data:{{
        labels: dates,
        datasets:[{{
            label:'每日盈亏',
            data:dailyPnL.map(v => v>=0?v:null), // 分离涨跌
            backgroundColor:GREEN,
            borderRadius:1,
            barPercentage:0.7,
        }},{{
            label:'每日亏损',
            data:dailyPnL.map(v => v<0?v:null),
            backgroundColor:RED,
            borderRadius:1,
            barPercentage:0.7,
        }}]
    }},
    options:{{
        responsive:true,maintainAspectRatio:false,
        interaction:{{mode:'index',intersect:false}},
        plugins:{{legend:{{display:false}}}},
        scales:{{
            x:{{stacked:true,grid:{{display:false}},ticks:{{color:TEXT_COLOR,maxTicksLimit:20,maxRotation:45}}}},
            y:{{stacked:true,grid:{{color:GRID_COLOR}},ticks:{{color:TEXT_COLOR,callback:v=>v?.toLocaleString()+' 元'}}}}
        }},
    }}
}});

// ---- 月度柱状图 ----
const monthlyData = {metrics.get('monthly',{})};
const monthLabels = Object.keys(monthlyData).sort();
const monthValues = monthLabels.map(k => Math.round(monthlyData[k]));
const monthColors = monthValues.map(v => v >= 0 ? GREEN : RED);

new Chart(document.getElementById('monthlyBarChart'), {{
    type:'bar',
    data:{{
        labels: monthLabels,
        datasets:[{{
            label:'月度盈亏',
            data:monthValues,
            backgroundColor:monthColors,
            borderRadius:4,
            barPercentage:0.65,
        }}]
    }},
    options:{{
        responsive:true,maintainAspectRatio:false,
        indexAxis:'y',
        plugins:{{legend:{{display:false}}}},
        scales:{{
            x:{{grid:{{color:GRID_COLOR}},ticks:{{color:TEXT_COLOR,callback:v=>v.toLocaleString()+' 元'}}}},
            y:{{grid:{{display:false}},ticks:{{color:TEXT_COLOR}}}}
        }},
    }}
}});
</script>
</body>
</html>"""

    with open(output_path, 'w', encoding='utf-8') as f:
        f.write(html)

    print(f"HTML 报告已保存到: {output_path}")
    return output_path


if __name__ == '__main__':
    pnl_csv = os.path.join(os.path.dirname(os.path.abspath(__file__)), "pnl_series.csv")
    pnl_df = pd.read_csv(pnl_csv)

    output_html = os.path.join(os.path.dirname(os.path.abspath(__file__)), "report.html")
    generate_html_report(pnl_df, output_html)
