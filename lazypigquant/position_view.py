""""
lazypigquant - 持仓市值透视
读取最新 position 文件，展示当前持仓及各标的市值变化。
标的名称直接取自 CSV 的 SecurityName，不再手动维护 NAME_MAP。
"""

import os
import re
import json
from datetime import datetime

import pandas as pd

# ============================================================
# 配置
# ============================================================
POSITION_DIR = r"C:\fileexportqmt\position"


def shorten_name(name):
    """缩短显示名称：去掉 LOF，去掉 ETF 及后面的所有文字（不含 ETF）"""
    name = str(name).strip()
    # 去掉 LOF 后缀
    name = re.sub(r'LOF$', '', name, flags=re.IGNORECASE).strip()
    # 去掉 ETF 及后面的文字，只保留 ETF 前面的部分
    m = re.search(r'ETF', name)
    if m:
        name = name[:m.start()].strip()
    return name


def find_latest_position_files(n=2):
    """找最新的 n 个 position CSV 文件（按文件修改时间排序）"""
    files = [f for f in os.listdir(POSITION_DIR) if f.endswith('_position.csv')]
    if not files:
        return []
    # 按文件修改时间排序（最新在最后）
    files.sort(key=lambda f: os.path.getmtime(os.path.join(POSITION_DIR, f)))
    return [os.path.join(POSITION_DIR, f) for f in files[-n:]]


def build_position_detail():
    """读取最新持仓及前一日持仓，计算市值变化"""
    files = find_latest_position_files(n=2)
    if not files:
        return None, None

    df_today = pd.read_csv(files[-1])
    today_date = os.path.basename(files[-1]).split('_')[0]
    fmt_date = f"{today_date[:4]}-{today_date[4:6]}-{today_date[6:8]}"

    # 过滤掉持仓为0的
    df_today = df_today[df_today['VolumeTotal'] > 0]
    if df_today.empty:
        return None, fmt_date

    # 合并前一日数据（计算日市值变化）
    if len(files) >= 2:
        df_yest = pd.read_csv(files[-2])
        df_today = df_today.merge(
            df_yest[['SecurityID', 'MarketValue']],
            on='SecurityID', how='left', suffixes=('', '_yest')
        )
        df_today['mv_change'] = df_today['MarketValue'] - df_today['MarketValue_yest']
    else:
        df_today['mv_change'] = 0.0

    # 计算持仓盈亏
    df_today['hold_pnl'] = df_today['MarketValue'] - df_today['Cost']

    # 构建记录列表（名称直接取自 CSV，截断到10字）
    records = []
    for _, row in df_today.iterrows():
        sid = int(row['SecurityID'])
        records.append({
            'SecurityID': sid,
            'name': shorten_name(str(row['SecurityName']).strip()),
            'volume': int(row['VolumeTotal']),
            'cost': round(float(row['Cost']), 2),
            'price': round(float(row['MarketPrice']), 4),
            'market_value': round(float(row['MarketValue']), 2),
            'mv_change': round(float(row['mv_change']), 2) if pd.notna(row['mv_change']) else 0.0,
            'hold_pnl': round(float(row['hold_pnl']), 2),
        })

    # 按市值降序排列
    records.sort(key=lambda x: x['market_value'], reverse=True)
    return records, fmt_date


def _esc(text):
    return str(text).replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;')


def generate_position_html(records, date_str, output_path=None):
    """生成持仓市值透视 HTML，返回 HTML 字符串（若 output_path 非空则同时写入文件）"""
    total_mv = sum(r['market_value'] for r in records)
    total_cost = sum(r['cost'] for r in records)
    total_pnl = round(total_mv - total_cost, 2)
    total_mv_change = sum(r['mv_change'] for r in records)
    now_str = datetime.now().strftime('%Y-%m-%d %H:%M')

    # ---- 表格行 ----
    tbody_rows = ""
    for r in records:
        pnl_cls = "positive" if r['hold_pnl'] >= 0 else "negative"
        chg_cls = "positive" if r['mv_change'] >= 0 else "negative"
        chg_str = f"{r['mv_change']:+,.0f}" if r['mv_change'] != 0 else "-"
        pnl_str = f"{r['hold_pnl']:+,.0f}"
        tbody_rows += (
            "<tr>"
            "<td>" + str(r['SecurityID']) + "</td>"
            "<td style='text-align:left;'>" + _esc(r['name']) + "</td>"
            "<td>" + f"{r['volume']:,}" + "</td>"
            "<td>" + f"{r['cost']:,.0f}" + "</td>"
            "<td>" + f"{r['price']:.3f}" + "</td>"
            "<td>" + f"{r['market_value']:,.0f}" + "</td>"
            "<td class='" + chg_cls + "'>" + chg_str + "</td>"
            "<td class='" + pnl_cls + "'>" + pnl_str + "</td>"
            "</tr>\n"
        )

    # ---- JS 数据 ----
    labels_js = json.dumps([r['name'] for r in records], ensure_ascii=False)
    mv_js = json.dumps([r['market_value'] for r in records])
    pnl_js = json.dumps([r['hold_pnl'] for r in records])
    chg_js = json.dumps([r['mv_change'] for r in records])

    # ---- 柱状图只取前4大盈利(绿) + 前4大亏损(红) ----
    # 持仓盈亏 top8
    pnl_pos = sorted([r for r in records if r['hold_pnl'] >= 0], key=lambda x: x['hold_pnl'], reverse=True)[:4]
    pnl_neg = sorted([r for r in records if r['hold_pnl'] < 0], key=lambda x: x['hold_pnl'])[:4]
    pnl_top8 = sorted(pnl_neg + pnl_pos, key=lambda x: x['hold_pnl'])
    pnl_top8_labels = json.dumps([r['name'] for r in pnl_top8], ensure_ascii=False)
    pnl_top8_data   = json.dumps([r['hold_pnl'] for r in pnl_top8])

    # 日市值变化 top8
    chg_pos = sorted([r for r in records if r['mv_change'] >= 0], key=lambda x: x['mv_change'], reverse=True)[:4]
    chg_neg = sorted([r for r in records if r['mv_change'] < 0], key=lambda x: x['mv_change'])[:4]
    chg_top8 = sorted(chg_neg + chg_pos, key=lambda x: x['mv_change'])
    chg_top8_labels = json.dumps([r['name'] for r in chg_top8], ensure_ascii=False)
    chg_top8_data   = json.dumps([r['mv_change'] for r in chg_top8])

    # 柱状图高度（最多8只标的）
    bar_height = max(280, max(len(pnl_top8), len(chg_top8)) * 38 + 60)

    pnl_cls = "positive" if total_pnl >= 0 else "negative"
    chg_cls = "positive" if total_mv_change >= 0 else "negative"

    # 饼图高度：根据标的数量和名称长度自适应
    max_name_len = max((len(r['name']) for r in records), default=10)
    pie_height = max(420, len(records) * 24 + max_name_len * 8 + 120)

    # 列表 join 拼接 HTML
    parts = []
    parts.append('<!DOCTYPE html>')
    parts.append('<html lang="zh-CN">')
    parts.append('<head>')
    parts.append('<meta charset="UTF-8">')
    parts.append('<meta name="viewport" content="width=device-width, initial-scale=1.0">')
    parts.append('<title>LazyPigQuant - 持仓市值透视</title>')
    parts.append('<script src="https://cdn.bootcdn.net/ajax/libs/Chart.js/4.4.1/chart.umd.min.js"></script>')

    # CSS - 每个属性都有冒号
    css = '''<style>
:root {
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
}
* { margin:0; padding:0; box-sizing:border-box; }
body { font-family: -apple-system, "Microsoft YaHei", sans-serif; background: var(--bg); color: var(--text); line-height:1.6; }
.container { max-width:1400px; margin:0 auto; padding:20px; }

.header { text-align:center; padding:30px 0; border-bottom:1px solid var(--border); margin-bottom:24px; }
.header h1 { font-size:28px; font-weight:700; letter-spacing:1px; color:#fff; margin-bottom:8px; }
.header .subtitle { font-size:14px; color:var(--text-dim); }
.header .update-time { font-size:12px; color:#555; margin-top:6px; }

.metrics-grid { display:grid; grid-template-columns:repeat(auto-fit,minmax(180px,1fr)); gap:16px; margin-bottom:24px; }
.metric-card { background:var(--card-bg); border:1px solid var(--border); border-radius:12px; padding:18px 20px; text-align:center; }
.metric-label { font-size:12px; color:var(--text-dim); margin-bottom:6px; text-transform:uppercase; letter-spacing:0.5px; }
.metric-value { font-size:26px; font-weight:700; }
.positive { color:var(--green); }
.negative { color:var(--red); }
.neutral { color:var(--blue); }
.purple { color:var(--purple); }

.chart-card { background:var(--card-bg); border:1px solid var(--border); border-radius:12px; padding:20px; margin-bottom:24px; }
.chart-title { font-size:16px; font-weight:600; margin-bottom:16px; padding-bottom:10px; border-bottom:1px solid var(--border); }
.chart-container { position:relative; height:380px; }

.table-card { background:var(--card-bg); border:1px solid var(--border); border-radius:12px; padding:20px; margin-bottom:24px; overflow-x:auto; }
.data-table { width:100%; border-collapse:collapse; font-size:13px; }
.data-table th { background:#161922; color:var(--text-dim); font-weight:600; padding:10px 12px; text-align:center; border-bottom:1px solid var(--border); position:sticky; top:0; }
.data-table td { padding:9px 12px; border-bottom:1px solid #1e2130; text-align:center; }
.data-table tr:hover { background:#1e2130; }
.data-table td:nth-child(2) { text-align:left; }
.table-scroll { max-height:600px; overflow-y:auto; }

.footer { text-align:center; padding:24px 0; border-top:1px solid var(--border); color:#555; font-size:13px; margin-top:32px; }

@media(max-width:900px){
    .metrics-grid{grid-template-columns:repeat(2,1fr);}
}
</style>'''
    parts.append(css)

    parts.append('</head>')
    parts.append('<body>')
    parts.append('<a href="/" style="display:inline-block;margin-bottom:16px;color:#3b82f6;text-decoration:none;font-size:13px;">← 返回首页</a>')
    parts.append('<div class="container">')

    parts.append('<!-- 标题 -->')
    parts.append('<div class="header">')
    parts.append('<h1>LazyPigQuant · 持仓市值透视</h1>')
    parts.append('<div class="subtitle">策略实盘收益分析 · 当前持仓及各标的市值变化</div>')
    parts.append('<div class="update-time">交易日：' + date_str + ' | 更新时间：' + now_str + '</div>')
    parts.append('</div>')

    parts.append('<!-- 指标卡片 -->')
    parts.append('<div class="metrics-grid">')
    parts.append('<div class="metric-card"><div class="metric-label">总持仓市值</div><div class="metric-value purple">' + f"{total_mv:,.0f}" + '</div></div>')
    parts.append('<div class="metric-card"><div class="metric-label">总持仓成本</div><div class="metric-value neutral">' + f"{total_cost:,.0f}" + '</div></div>')
    parts.append('<div class="metric-card"><div class="metric-label">总持仓盈亏</div><div class="metric-value ' + pnl_cls + '">' + f"{total_pnl:+,.0f}" + '</div></div>')
    parts.append('<div class="metric-card"><div class="metric-label">日市值变化</div><div class="metric-value ' + chg_cls + '">' + f"{total_mv_change:+,.0f}" + '</div></div>')
    parts.append('<div class="metric-card"><div class="metric-label">持仓标的数</div><div class="metric-value neutral">' + str(len(records)) + '</div></div>')
    parts.append('</div>')

    parts.append('<!-- 持仓市值分布（饼图） -->')
    parts.append('<div class="chart-card">')
    parts.append('<div class="chart-title">持仓市值分布 <span style="font-size:13px;color:var(--text-dim);">`（圆饼图，单位：元）</span></div>')
    parts.append('<div class="chart-container" style="height:' + str(pie_height) + 'px;"><canvas id="mvChart"></canvas></div>')
    parts.append('</div>')

    parts.append('<!-- 持仓盈亏分布 -->')
    parts.append('<div class="chart-card">')
    parts.append('<div class="chart-title">持仓盈亏分布 <span style="font-size:13px;color:var(--text-dim);">`（单位：元，绿色=盈利，红色=亏损）</span></div>')
    parts.append('<div class="chart-container" style="height:' + str(bar_height) + 'px;"><canvas id="pnlChart"></canvas></div>')
    parts.append('</div>')

    parts.append('<!-- 日市值变化分布 -->')
    parts.append('<div class="chart-card">')
    parts.append('<div class="chart-title">日市值变化分布 <span style="font-size:13px;color:var(--text-dim);">`（单位：元，对比前一交易日）</span></div>')
    parts.append('<div class="chart-container" style="height:' + str(bar_height) + 'px;"><canvas id="chgChart"></canvas></div>')
    parts.append('</div>')

    parts.append('<!-- 持仓明细表格 -->')
    parts.append('<div class="table-card">')
    parts.append('<div class="chart-title">持仓明细 <span style="font-size:13px;color:var(--text-dim);">`共 ' + str(len(records)) + ' 只标的</span></div>')
    parts.append('<div class="table-scroll">')
    parts.append('<table class="data-table">')
    parts.append('<thead><tr><th>代码</th><th>名称</th><th>持仓数量</th><th>持仓成本</th><th>当前市价</th><th>当前市值</th><th>日市值变化</th><th>持仓盈亏</th></tr></thead>')
    parts.append('<tbody>')
    parts.append(tbody_rows)
    parts.append('</tbody>')
    parts.append('</table>')
    parts.append('</div>')
    parts.append('</div>')

    parts.append('<div class="footer">')
    parts.append('<p>LazyPigQuant v1.0 · 持仓市值透视</p>')
    parts.append('<p>持仓盈亏 = 当前市值 - 持仓成本 · 日市值变化 = 今日市值 - 昨日市值</p>')
    parts.append('</div>')

    parts.append('</div>')

    # ---- Chart.js JS ----
    # 注意：JS 字符串拼接，避免 f-string 中的引号冲突
    js_block = '''<script>
const labels = ''' + labels_js + ''';
const mvData = ''' + mv_js + ''';
const pnlData = ''' + pnl_js + ''';
const chgData = ''' + chg_js + ''';
const pnlTop8Labels = ''' + pnl_top8_labels + ''';
const pnlTop8Data   = ''' + pnl_top8_data + ''';
const chgTop8Labels = ''' + chg_top8_labels + ''';
const chgTop8Data   = ''' + chg_top8_data + ''';
const GRID_COLOR = '#2a2e3b';
const TEXT_COLOR = '#888';

// ---- 持仓市值分布（饼图）----
const pieColors = labels.map((_,i) => `hsl(${Math.round(i * 360 / labels.length)}, 65%, 55%)`);
new Chart(document.getElementById('mvChart'), {
    type:'doughnut',
    data:{
        labels: labels,
        datasets:[{
            data: mvData,
            backgroundColor: pieColors.map(c => c + 'cc'),
            borderColor: '#1a1d27',
            borderWidth: 2,
        }]
    },
    options:{
        responsive:true, maintainAspectRatio:false,
        plugins:{
            legend:{
                display:true,
                position:'right',
                labels:{color:TEXT_COLOR, font:{size:11}, padding:12, boxWidth:12}
            },
            tooltip:{
                callbacks:{
                    label:function(ctx){
                        const total = ctx.dataset.data.reduce((a,b)=>a+b,0);
                        const pct = ((ctx.raw/total)*100).toFixed(1);
                        return ctx.label + ': ¥' + ctx.raw.toLocaleString() + ' (' + pct + '%)';
                    }
                }
            }
        },
    }
});

// ---- 持仓盈亏分布（只展示前4大盈利+前4大亏损）----
new Chart(document.getElementById('pnlChart'), {
    type:'bar',
    data:{
        labels: pnlTop8Labels,
        datasets:[{
            label:'持仓盈亏',
            data: pnlTop8Data,
            backgroundColor: pnlTop8Data.map(v => v>=0 ? 'rgba(34,197,94,0.7)' : 'rgba(239,68,68,0.7)'),
            borderRadius:4,
            barPercentage:0.6,
        }]
    },
    options:{
        responsive:true, maintainAspectRatio:false,
        indexAxis:'y',
        plugins:{legend:{display:false}},
        scales:{
            x:{grid:{color:GRID_COLOR},ticks:{color:TEXT_COLOR,callback:v=>v.toLocaleString()+' 元'}},
            y:{grid:{display:false},ticks:{color:TEXT_COLOR,font:{size:11}}}
        },
    }
});

// ---- 日市值变化分布（只展示前4大盈利+前4大亏损）----
new Chart(document.getElementById('chgChart'), {
    type:'bar',
    data:{
        labels: chgTop8Labels,
        datasets:[{
            label:'日市值变化',
            data: chgTop8Data,
            backgroundColor: chgTop8Data.map(v => v>=0 ? 'rgba(34,197,94,0.7)' : 'rgba(239,68,68,0.7)'),
            borderRadius:4,
            barPercentage:0.6,
        }]
    },
    options:{
        responsive:true, maintainAspectRatio:false,
        indexAxis:'y',
        plugins:{legend:{display:false}},
        scales:{
            x:{grid:{color:GRID_COLOR},ticks:{color:TEXT_COLOR,callback:v=>v.toLocaleString()+' 元'}},
            y:{grid:{display:false},ticks:{color:TEXT_COLOR,font:{size:11}}}
        },
    }
});
</script>'''
    parts.append(js_block)

    parts.append('</body>')
    parts.append('</html>')

    html = '\n'.join(parts)

    if output_path:
        with open(output_path, 'w', encoding='utf-8') as f:
            f.write(html)
        print(f"持仓市值透视报告已保存到: {output_path}")

    return html


if __name__ == '__main__':
    records, date_str = build_position_detail()
    if records is None:
        print("未找到持仓数据")
    else:
        output_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "position_report.html")
        generate_position_html(records, date_str, output_path)
        print(f"交易日：{date_str}")
        print(f"标的数：{len(records)}")
        print(f"总持仓市值：{sum(r['market_value'] for r in records):,.0f}")
        print(f"总持仓成本：{sum(r['cost'] for r in records):,.0f}")
        print(f"总持仓盈亏：{sum(r['hold_pnl'] for r in records):+,.0f}")
        print(f"日市值变化：{sum(r['mv_change'] for r in records):+,.0f}")
