"""
lazypigquant - 今日各标的买卖明细
读取最新交易日的 trades 文件，按标的展示买入/卖出/净买卖金额。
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
DATA_ROOT = r"C:\fileexportqmt"
TRADES_DIR = os.path.join(DATA_ROOT, "trades")
POSITION_DIR = os.path.join(DATA_ROOT, "position")

# 选择性回溯配置路径
SELECTIVE_CONFIG_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "selective_config.json")


def get_dynamic_universe():
    """从最新持仓文件读取所有标的代码，合并 SELECTIVE_START_DATE 中的品种"""
    codes = set()

    # 1. 从持仓文件获取
    if os.path.isdir(POSITION_DIR):
        files = [f for f in os.listdir(POSITION_DIR) if f.endswith("_position.csv")]
        if files:
            latest = sorted(files)[-1]
            fpath = os.path.join(POSITION_DIR, latest)
            try:
                df = pd.read_csv(fpath)
                codes.update(int(sid) for sid in df['SecurityID'].unique() if sid > 0)
            except Exception:
                pass

    # 2. 合并 SELECTIVE_START_DATE 中的品种
    try:
        import json
        with open(SELECTIVE_CONFIG_PATH, "r", encoding="utf-8") as f:
            raw = json.load(f)
        codes.update(int(k) for k in raw.keys())
    except (FileNotFoundError, json.JSONDecodeError, ValueError):
        pass

    return sorted(codes)


UNIVERSE_INT = []  # 不再使用，由 get_dynamic_universe() 替代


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





def extract_date_from_filename(filepath):
    basename = os.path.basename(filepath)
    match = re.match(r'(\d{8})_', basename)
    if match:
        return match.group(1)
    return None


def find_latest_trade_file():
    """找最新的 trades CSV 文件"""
    files = [f for f in os.listdir(TRADES_DIR) if f.endswith('.csv')]
    if not files:
        return None, None
    files.sort(reverse=True)
    for f in files:
        date_str = extract_date_from_filename(f)
        if date_str:
            return os.path.join(TRADES_DIR, f), date_str
    return None, None


def build_today_flow_detail():
    """读取最新交易日的 trades，按标的统计买入/卖出/净买卖"""
    filepath, date_str = find_latest_trade_file()
    if not filepath:
        return None, None

    if os.path.getsize(filepath) < 5:
        return None, date_str

    df = pd.read_csv(filepath)
    if df.empty:
        return None, date_str

    # 过滤 universe（动态读取）
    uni = get_dynamic_universe()
    df = df[df['SecurityID'].isin(uni)]
    if df.empty:
        return None, date_str

    # 格式日期
    fmt_date = f"{date_str[:4]}-{date_str[4:6]}-{date_str[6:8]}"

    # 按标的汇总
    records = []
    for sid in df['SecurityID'].unique():
        sid_int = int(sid)
        sub = df[df['SecurityID'] == sid]
        buys = sub[sub['Direction'] == 48]
        sells = sub[sub['Direction'] == 49]

        buy_amt = float(buys['TradeNotional'].sum()) if not buys.empty else 0.0
        sell_amt = float(sells['TradeNotional'].sum()) if not sells.empty else 0.0
        net = round(buy_amt - sell_amt, 2)
        total_amt = round(buy_amt + sell_amt, 2)
        buy_count = len(buys)
        sell_count = len(sells)

        records.append({
            'SecurityID': sid_int,
            'name': shorten_name(str(df[df['SecurityID'] == sid_int].iloc[0]['SecurityName'])),
            'buy_amount': round(buy_amt, 2),
            'sell_amount': round(sell_amt, 2),
            'net_flow': net,
            'total_amt': total_amt,
            'buy_count': buy_count,
            'sell_count': sell_count,
        })

    # 排序：净买入（net_flow>=0）排前面，净卖出排后面
    # 同类内按总买卖金额（买入+卖出）降序排列
    records.sort(key=lambda x: (x['net_flow'] < 0, x['total_amt']), reverse=True)
    return records, fmt_date


def _esc(text):
    """转义 HTML 特殊字符"""
    return str(text).replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;')


def generate_today_flow_html(records, date_str, output_path):
    """生成今日各标的买卖明细 HTML"""
    total_buy = sum(r['buy_amount'] for r in records)
    total_sell = sum(r['sell_amount'] for r in records)
    total_net = round(total_buy - total_sell, 2)
    total_trades = sum(r['buy_count'] + r['sell_count'] for r in records)
    now_str = datetime.now().strftime('%Y-%m-%d %H:%M')

    # ---- 表格行 ----
    tbody_rows = ""
    for r in records:
        cls = "positive" if r['net_flow'] >= 0 else "negative"
        buy_str = f"{r['buy_amount']:,.0f}" if r['buy_amount'] > 0 else "-"
        sell_str = f"{r['sell_amount']:,.0f}" if r['sell_amount'] > 0 else "-"
        net_str = f"{r['net_flow']:+,.0f}"
        tbody_rows += (
            "<tr>"
            "<td>" + str(r['SecurityID']) + "</td>"
            "<td style='text-align:left;'>" + _esc(r['name']) + "</td>"
            "<td class='positive'>" + buy_str + "</td>"
            "<td class='negative'>" + sell_str + "</td>"
            "<td class='" + cls + "'>" + net_str + "</td>"
            "<td>" + str(r['buy_count']) + "</td>"
            "<td>" + str(r['sell_count']) + "</td>"
            "</tr>\n"
        )

    # ---- JS 数据 ----
    labels_js = json.dumps([r['name'] for r in records], ensure_ascii=False)
    buy_js = json.dumps([r['buy_amount'] for r in records])
    sell_js = json.dumps([r['sell_amount'] for r in records])
    net_js = json.dumps([r['net_flow'] for r in records])

    net_cls = "positive" if total_net >= 0 else "negative"

    # 使用列表 join 拼接，彻底避免字符串嵌套地狱
    parts = []
    parts.append('<!DOCTYPE html>')
    parts.append('<html lang="zh-CN">')
    parts.append('<head>')
    parts.append('<meta charset="UTF-8">')
    parts.append('<meta name="viewport" content="width=device-width, initial-scale=1.0">')
    parts.append('<title>LazyPigQuant - 今日买卖明细</title>')
    parts.append('<script src="https://cdn.bootcdn.net/ajax/libs/Chart.js/4.4.1/chart.umd.min.js"></script>')

    parts.append("""
<style>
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

.chart-card { background:var(--card-bg); border:1px solid var(--border); border-radius:12px; padding:20px; margin-bottom:24px; }
.chart-title { font-size:16px; font-weight:600; margin-bottom:16px; padding-bottom:10px; border-bottom:1px solid var(--border); }
.chart-container { position:relative; height:360px; }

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
</style>
""")

    parts.append('</head>')
    parts.append('<body>')
    parts.append('<a href="/" style="display:inline-block;margin-bottom:16px;color:#3b82f6;text-decoration:none;font-size:13px;">← 返回首页</a>')
    parts.append('<div class="container">')

    parts.append('<!-- 标题 -->')
    parts.append('<div class="header">')
    parts.append('<h1>LazyPigQuant · 今日买卖明细</h1>')
    parts.append('<div class="subtitle">策略实盘收益分析 · 各标的买入/卖出/净买卖金额</div>')
    parts.append('<div class="update-time">交易日：' + date_str + ' | 更新时间：' + now_str + '</div>')
    parts.append('</div>')

    parts.append('<!-- 指标卡片 -->')
    parts.append('<div class="metrics-grid">')
    parts.append('<div class="metric-card"><div class="metric-label">总买入金额</div><div class="metric-value positive">+' + f"{total_buy:,.0f}" + '</div></div>')
    parts.append('<div class="metric-card"><div class="metric-label">总卖出金额</div><div class="metric-value negative">-' + f"{total_sell:,.0f}" + '</div></div>')
    parts.append('<div class="metric-card"><div class="metric-label">净买卖金额</div><div class="metric-value ' + net_cls + '">' + f"{total_net:+,.0f}" + '</div></div>')
    parts.append('<div class="metric-card"><div class="metric-label">成交笔数</div><div class="metric-value neutral">' + str(total_trades) + '</div></div>')
    parts.append('</div>')

    parts.append('<!-- 各标的买入金额 -->')
    parts.append('<div class="chart-card">')
    parts.append('<div class="chart-title">各标的买入金额 <span style="font-size:13px;color:var(--text-dim);">（单位：元）</span></div>')
    parts.append('<div class="chart-container"><canvas id="buyChart"></canvas></div>')
    parts.append('</div>')

    parts.append('<!-- 各标的卖出金额 -->')
    parts.append('<div class="chart-card">')
    parts.append('<div class="chart-title">各标的卖出金额 <span style="font-size:13px;color:var(--text-dim);">（单位：元）</span></div>')
    parts.append('<div class="chart-container"><canvas id="sellChart"></canvas></div>')
    parts.append('</div>')

    parts.append('<!-- 各标的净买卖 -->')
    parts.append('<div class="chart-card">')
    parts.append('<div class="chart-title">各标的净买卖金额 <span style="font-size:13px;color:var(--text-dim);">（正=净买入，负=净卖出）</span></div>')
    parts.append('<div class="chart-container"><canvas id="netChart"></canvas></div>')
    parts.append('</div>')

    parts.append('<!-- 明细表格 -->')
    parts.append('<div class="table-card">')
    parts.append('<div class="chart-title">各标的买卖明细 <span style="font-size:13px;color:var(--text-dim);">共 ' + str(len(records)) + ' 只标的</span></div>')
    parts.append('<div class="table-scroll">')
    parts.append('<table class="data-table">')
    parts.append('<thead><tr><th>代码</th><th>名称</th><th>买入金额</th><th>卖出金额</th><th>净买卖</th><th>买入笔数</th><th>卖出笔数</th></tr></thead>')
    parts.append('<tbody>')
    parts.append(tbody_rows)
    parts.append('</tbody>')
    parts.append('</table>')
    parts.append('</div>')
    parts.append('</div>')

    parts.append('<div class="footer">')
    parts.append('<p>LazyPigQuant v1.0 · 今日买卖明细</p>')
    parts.append('<p>Direction=48 买入 · Direction=49 卖出 · 净买卖=买入金额-卖出金额</p>')
    parts.append('</div>')

    parts.append('</div>')

    parts.append("""
<script>
const labels = """ + labels_js + """;
const buyData = """ + buy_js + """;
const sellData = """ + sell_js + """;
const netData = """ + net_js + """;
const GRID_COLOR = '#2a2e3b';
const TEXT_COLOR = '#888';

// ---- 各标的买入金额 ----
new Chart(document.getElementById('buyChart'), {
    type:'bar',
    data:{
        labels: labels,
        datasets:[{
            label:'买入金额',
            data: buyData,
            backgroundColor:'rgba(34,197,94,0.7)',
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

// ---- 各标的卖出金额 ----
new Chart(document.getElementById('sellChart'), {
    type:'bar',
    data:{
        labels: labels,
        datasets:[{
            label:'卖出金额',
            data: sellData,
            backgroundColor:'rgba(239,68,68,0.7)',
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

// ---- 各标的净买卖 ----
new Chart(document.getElementById('netChart'), {
    type:'bar',
    data:{
        labels: labels,
        datasets:[{
            label:'净买卖',
            data: netData,
            backgroundColor: netData.map(v => v>=0 ? 'rgba(34,197,94,0.7)' : 'rgba(239,68,68,0.7)'),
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
</script>
""")

    parts.append('</body>')
    parts.append('</html>')

    html = '\n'.join(parts)

    with open(output_path, 'w', encoding='utf-8') as f:
        f.write(html)
    print(f"今日买卖明细报告已保存到: {output_path}")


if __name__ == '__main__':
    records, date_str = build_today_flow_detail()
    if records is None:
        print("未找到今日交易数据")
    else:
        output_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "flow_report.html")
        generate_today_flow_html(records, date_str, output_path)
        print(f"交易日：{date_str}")
        print(f"标的数：{len(records)}")
        print(f"总买入：{sum(r['buy_amount'] for r in records):,.0f}")
        print(f"总卖出：{sum(r['sell_amount'] for r in records):,.0f}")
        print(f"净买卖：{sum(r['net_flow'] for r in records):+,.0f}")
