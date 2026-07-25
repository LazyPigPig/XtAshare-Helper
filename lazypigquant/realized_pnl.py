# -*- coding: utf-8 -*-
"""
已实现收益计算引擎 —— LIFO 核算法

读取 QMT 导出的逐笔成交流水，对每只标的按 LIFO（后进先出）
匹配买卖，计算每笔卖出对应的已实现盈亏。

输出:
- 按标的汇总的已实现收益表
- 按日期汇总的已实现收益序列
"""
import csv
import json
import logging
import os
import re
from collections import defaultdict

logger = logging.getLogger(__name__)

# 交易数据路径
TRADES_DIR = r"C:\fileexportqmt\trades"
POSITION_DIR = r"C:\fileexportqmt\position"

# 关注的品种列表（从最新持仓文件自动读取）
UNIVERSE = None  # 懒加载，首次调用时从position文件读取

# 选择性回溯：指定标的从某个日期开始计算，之前的流水忽略
# 从 JSON 配置文件读取，可通过 /adapter 页面修改
SELECTIVE_CONFIG_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "selective_config.json")

def get_selective_start_date():
    """读取选择性回溯配置"""
    try:
        with open(SELECTIVE_CONFIG_PATH, "r", encoding="utf-8") as f:
            raw = json.load(f)
        return {int(k): v for k, v in raw.items() if not k.startswith("_")}
    except (FileNotFoundError, json.JSONDecodeError, ValueError):
        return {}

def get_start_pnl():
    """读取起始 PnL 配置"""
    try:
        with open(SELECTIVE_CONFIG_PATH, "r", encoding="utf-8") as f:
            raw = json.load(f)
        return float(raw.get("_start_pnl", 0))
    except (FileNotFoundError, json.JSONDecodeError, ValueError, TypeError):
        return 0


def get_initial_capital():
    """读取初始本金配置"""
    try:
        with open(SELECTIVE_CONFIG_PATH, "r", encoding="utf-8") as f:
            raw = json.load(f)
        return float(raw.get("_initial_capital", 0))
    except (FileNotFoundError, json.JSONDecodeError, ValueError, TypeError):
        return 0


def get_universe():
    """从最新持仓文件读取所有标的代码"""
    global UNIVERSE
    if UNIVERSE is not None:
        return UNIVERSE

    if not os.path.isdir(POSITION_DIR):
        logger.warning(f"持仓目录不存在: {POSITION_DIR}")
        UNIVERSE = []
        return UNIVERSE

    files = [f for f in os.listdir(POSITION_DIR) if f.endswith("_position.csv")]
    if not files:
        logger.warning("没有持仓文件")
        UNIVERSE = []
        return UNIVERSE

    latest = sorted(files)[-1]
    fpath = os.path.join(POSITION_DIR, latest)

    codes = []
    with open(fpath, "r", encoding="utf-8-sig") as f:
        for row in csv.DictReader(f):
            try:
                sid = int(row.get("SecurityID", 0))
            except (ValueError, TypeError):
                continue
            if sid == 0:
                continue
            codes.append(sid)

    logger.info(f"Universe 从 {latest} 加载: {len(codes)} 只标的")
    UNIVERSE = codes
    return UNIVERSE

# ============================================================
#  工具函数
# ============================================================

def shorten_name(name):
    """缩短名称：去掉 LOF/ETF 后缀"""
    name = re.sub(r'LOF$', '', name).strip()
    m = re.search(r'ETF', name)
    if m:
        name = name[:m.start()].strip()
    return name


def get_trade_files():
    """获取所有交易流水文件，按日期排序"""
    if not os.path.isdir(TRADES_DIR):
        logger.warning(f"交易数据目录不存在: {TRADES_DIR}")
        return []
    files = [f for f in os.listdir(TRADES_DIR) if f.endswith("_trades.csv")]
    files.sort()  # 按文件名排序 = 按日期排序
    return [os.path.join(TRADES_DIR, f) for f in files]


def get_position_date_str(trade_date=None):
    """获取最新持仓文件的日期"""
    if not os.path.isdir(POSITION_DIR):
        return None
    files = [f for f in os.listdir(POSITION_DIR) if f.endswith("_position.csv")]
    if not files:
        return None
    latest = sorted(files)[-1]
    return latest.replace("_position.csv", "")


# ============================================================
#  LIFO 已实现收益计算
# ============================================================

def calc_realized_pnl_lifo():
    """
    对所有交易流水进行 LIFO 已实现收益核算

    返回:
        stocks_result: {SecurityID: {name, lots, realized_pnl, realized_count,
                                     total_buy_vol, total_sell_vol, ...}}
        daily_result: {date_str: total_realized_pnl}
        daily_sells: {date_str: [{sec_id, name, volume, price, buy_price,
                                  realized_pnl, sell_amount, buy_amount}, ...]}
    """
    trade_files = get_trade_files()
    if not trade_files:
        return {}, {}, {}

    universe = get_universe()
    if not universe:
        return {}, {}, {}

    # LIFO 仓位管理：{SecurityID: [(price, volume), ...]}
    # 最近买入的在末尾（后进），卖出时从末尾开始匹配
    positions = defaultdict(list)

    stocks_result = defaultdict(lambda: {
        "name": "", "realized_pnl": 0.0, "realized_count": 0,
        "total_buy_vol": 0, "total_sell_vol": 0,
        "total_buy_amount": 0.0, "total_sell_amount": 0.0,
        "remaining_vol": 0,
    })

    # 按天统计已实现收益
    daily_result = defaultdict(float)

    # 逐笔卖出流水明细
    daily_sells = defaultdict(list)

    # 把所有流水汇聚，按文件顺序逐行处理，分标的构建 LIFO 队列
    for filepath in trade_files:
        with open(filepath, "r", encoding="utf-8-sig") as f:
            for row in csv.DictReader(f):
                try:
                    sec_id = int(row.get("SecurityID", 0))
                except (ValueError, TypeError):
                    continue

                # 只算关注的品种
                if sec_id not in universe:
                    continue

                trade_date = row.get("TradingDay", "")  # YYYYMMDD（提前获取，用于选择性回溯判断）

                # 选择性回溯：对部分标的忽略指定日期之前的交易
                if sec_id in get_selective_start_date() and trade_date < get_selective_start_date()[sec_id]:
                    continue

                direction = int(row.get("Direction", 0))
                volume = int(float(row.get("TradeVolume", 0)))
                price = float(row.get("TradePrice", 0))
                name = row.get("SecurityName", str(sec_id))
                # trade_date 已提前获取

                # 初始化标的仓位栈
                if sec_id not in positions:
                    positions[sec_id] = []  # [(price, volume), ...]

                stock_info = stocks_result[sec_id]
                stock_info["name"] = shorten_name(name)

                if direction == 48:  # 买入
                    stock_info["total_buy_vol"] += volume
                    stock_info["total_buy_amount"] += volume * price
                    stock_info["remaining_vol"] += volume
                    # 推入 LIFO 栈（末尾 = 后进）
                    positions[sec_id].append((price, volume))

                elif direction == 49:  # 卖出
                    # 空栈时跳过本次卖出（没有初始持仓数据，无法匹配）
                    if not positions[sec_id]:
                        continue

                    sell_amount = volume * price
                    stock_info["total_sell_vol"] += volume
                    stock_info["total_sell_amount"] += sell_amount
                    stock_info["remaining_vol"] -= volume

                    remaining_sell = volume

                    while remaining_sell > 0 and positions[sec_id]:
                        lot_price, lot_vol = positions[sec_id][-1]

                        if lot_vol <= remaining_sell:
                            # 整笔匹配
                            realized = lot_vol * (price - lot_price)
                            stock_info["realized_pnl"] += realized
                            daily_result[trade_date] += realized
                            stock_info["realized_count"] += 1
                            remaining_sell -= lot_vol
                            positions[sec_id].pop()
                            # 记录逐笔卖出流水
                            daily_sells[trade_date].append({
                                "sec_id": sec_id,
                                "name": shorten_name(name),
                                "volume": lot_vol,
                                "price": price,
                                "buy_price": lot_price,
                                "realized_pnl": round(realized, 2),
                                "sell_amount": round(lot_vol * price, 2),
                                "buy_amount": round(lot_vol * lot_price, 2),
                            })
                        else:
                            # 部分匹配：拆分该笔买入
                            realized = remaining_sell * (price - lot_price)
                            stock_info["realized_pnl"] += realized
                            daily_result[trade_date] += realized
                            stock_info["realized_count"] += 1
                            positions[sec_id][-1] = (lot_price, lot_vol - remaining_sell)
                            # 记录逐笔卖出流水
                            daily_sells[trade_date].append({
                                "sec_id": sec_id,
                                "name": shorten_name(name),
                                "volume": remaining_sell,
                                "price": price,
                                "buy_price": lot_price,
                                "realized_pnl": round(realized, 2),
                                "sell_amount": round(remaining_sell * price, 2),
                                "buy_amount": round(remaining_sell * lot_price, 2),
                            })
                            remaining_sell = 0

    # 清理空标的
    stocks_result = {k: dict(v) for k, v in stocks_result.items()
                     if v["total_buy_vol"] > 0 or v["total_sell_vol"] > 0}

    # 按日期排序每笔流水
    for date_key in daily_sells:
        daily_sells[date_key].sort(key=lambda x: x["sec_id"])

    return dict(stocks_result), dict(daily_result), dict(daily_sells)


# ============================================================
#  补充：用持仓数据获取最新市价
# ============================================================

def get_latest_prices():
    """从最新持仓文件获取各标的的最新市价"""
    date_str = get_position_date_str()
    if not date_str:
        return {}

    filepath = os.path.join(POSITION_DIR, f"{date_str}_position.csv")
    if not os.path.exists(filepath):
        return {}

    prices = {}
    with open(filepath, "r", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        for row in reader:
            try:
                sec_id = int(row.get("SecurityID", 0))
            except (ValueError, TypeError):
                continue
            prices[sec_id] = float(row.get("MarketPrice", 0))
    return prices


# ============================================================
#  汇总统计
# ============================================================

def calc_realized_pnl_summary():
    """
    计算完整的已实现收益汇总

    返回:
        stocks: list[dict] 按标的排列的已实现收益详情
        total_realized: 总已实现收益
        total_trades: 总交易次数
        daily_data: list[dict] 按天的已实现收益序列
        daily_sells: dict 按天分组的逐笔卖出流水
    """
    stocks_dict, daily_dict, daily_sells = calc_realized_pnl_lifo()
    prices = get_latest_prices()

    # 按标的汇总
    stocks = []
    for sec_id, info in stocks_dict.items():
        price = prices.get(sec_id, 0)
        remaining_value = info["remaining_vol"] * price
        stocks.append({
            "sec_id": sec_id,
            "name": info["name"],
            "realized_pnl": round(info["realized_pnl"], 2),
            "realized_count": info["realized_count"],
            "buy_vol": info["total_buy_vol"],
            "sell_vol": info["total_sell_vol"],
            "buy_amount": round(info["total_buy_amount"], 2),
            "sell_amount": round(info["total_sell_amount"], 2),
            "remaining_vol": info["remaining_vol"],
            "remaining_value": round(remaining_value, 2),
        })

    # 按已实现收益排序（从高到低）
    stocks.sort(key=lambda x: x["realized_pnl"], reverse=True)

    total_realized = sum(s["realized_pnl"] for s in stocks)
    total_trades = sum(s["realized_count"] for s in stocks)

    # 构建按天的累计序列
    daily_series = []
    cum = 0.0
    if daily_dict:
        for date_str in sorted(daily_dict.keys()):
            cum += daily_dict[date_str]
            daily_series.append({"date": date_str, "pnl": round(daily_dict[date_str], 2), "cum": round(cum, 2)})

    return stocks, total_realized, total_trades, daily_series, dict(daily_sells)


# ============================================================
#  HTML 生成
# ============================================================

def build_realized_pnl_html(stocks=None, total_realized=None, total_trades=None, daily_data=None, daily_sells=None):
    """
    生成已实现收益 HTML 页面
    """
    if stocks is None:
        stocks, total_realized, total_trades, daily_data, daily_sells = calc_realized_pnl_summary()

    # 构建累计收益序列
    cum_pnl = 0.0
    daily_chart = []
    if daily_data:
        if isinstance(daily_data, dict):
            date_keys = sorted(daily_data.keys())
        else:
            date_keys = [d["date"] for d in daily_data]
            daily_data = {d["date"]: d["pnl"] for d in daily_data}
        for date_str in date_keys:
            d_pnl = daily_data[date_str]
            cum_pnl += d_pnl
            daily_chart.append({"d": date_str[:4]+"-"+date_str[4:6]+"-"+date_str[6:], "p": round(cum_pnl, 2), "dp": round(d_pnl, 2)})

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
        .day-header { background: rgba(59,130,246,0.08); font-weight: 600; }
        .day-header td { padding: 10px 12px; border-bottom: 1px solid var(--border); }
        .day-total-row { background: rgba(34,197,94,0.04); font-weight: 600; }
        .day-total-row td { border-top: 1px solid var(--border); }
    </style>"""

    # 导航
    nav = '<a href="/" class="nav-link">← 返回首页</a>'

    # 标题
    title = '<div class="page-title">已实现收益（LIFO）</div>'
    subtitle = '<div class="page-subtitle">基于逐笔成交流水的后进先出法核算</div>'

    # 汇总指标
    trade_days = len(daily_chart) if daily_chart else 0
    avg_daily_pnl = round(total_realized / trade_days, 2) if trade_days > 0 else 0
    daily_pnl_values = [d["dp"] for d in daily_chart]
    _std = round((sum((v - avg_daily_pnl) ** 2 for v in daily_pnl_values) / trade_days) ** 0.5, 2) if trade_days > 0 else 0
    avg_cls = "positive" if avg_daily_pnl >= 0 else "negative"
    pnl_class = "positive" if total_realized >= 0 else "negative"
    metrics = f"""
    <div class="metrics-grid">
        <div class="metric-card">
            <div class="metric-label">总已实现收益</div>
            <div class="metric-value {pnl_class}">{fmt_money(total_realized)}</div>
        </div>
        <div class="metric-card">
            <div class="metric-label">涉及交易笔数</div>
            <div class="metric-value neutral">{fmt_int(total_trades)}</div>
        </div>
        <div class="metric-card">
            <div class="metric-label">交易天数</div>
            <div class="metric-value neutral">{fmt_int(trade_days)}</div>
        </div>
        <div class="metric-card">
            <div class="metric-label">平均每天收益</div>
            <div class="metric-value {avg_cls}">{fmt_money(avg_daily_pnl)}</div>
        </div>
    </div>"""

    # 选择性回溯提示
    selective_notice = ""
    _selective_conf = get_selective_start_date()
    if _selective_conf:
        name_map = {s['sec_id']: s['name'] for s in stocks}
        items = []
        for sid, date in _selective_conf.items():
            sname = name_map.get(sid, str(sid))
            items.append(f"{sname}({sid}) from {date[:4]}-{date[4:6]}-{date[6:]}")
        selective_notice = f"""
    <div style="background: rgba(245,158,11,0.1); border: 1px solid rgba(245,158,11,0.3); border-radius: 8px; padding: 10px 14px; margin-bottom: 16px; font-size: 13px; color: var(--orange);">
        ⚡ 选择性回溯: {'; '.join(items)}
    </div>"""

    # 按标的明细表
    table_rows = []
    for s in stocks:
        pnl_cls = "positive" if s["realized_pnl"] >= 0 else "negative"
        table_rows.append(f"""<tr>
            <td>{s["name"]}</td>
            <td>{s["sec_id"]}</td>
            <td class="{pnl_cls}">{fmt_money(s["realized_pnl"])}</td>
            <td>{s["realized_count"]}</td>
            <td>{fmt_int(s["buy_vol"])}</td>
            <td>{fmt_int(s["sell_vol"])}</td>
            <td>{fmt_int(s["remaining_vol"])}</td>
            <td>{fmt_money(s["remaining_value"])}</td>
        </tr>""")

    table = f"""
    <div class="section-title">按标的明细</div>
    <div style="overflow-x: auto; max-height: 500px; overflow-y: auto;">
    <table class="data-table">
        <thead><tr>
            <th>名称</th><th>代码</th><th>已实现收益</th><th>交易笔数</th>
            <th>买入量</th><th>卖出量</th><th>剩余持仓</th><th>持仓市值</th>
        </tr></thead>
        <tbody>{"".join(table_rows)}</tbody>
    </table></div>"""

    # 预构建按日表格行（原有简洁版，保留在累计曲线下方）
    daily_rows_str = ""
    for r in reversed(daily_chart):
        pnl_cls = "positive" if r["dp"] >= 0 else "negative"
        cum_cls = "positive" if r["p"] >= 0 else "negative"
        daily_rows_str += f'<tr><td>{r["d"]}</td><td class="{pnl_cls}">{fmt_money(r["dp"])}</td><td class="{cum_cls}">{fmt_money(r["p"])}</td></tr>\n'

    # 构建逐笔卖出流水 — 按天分组详情
    daily_sell_rows = ""
    if daily_sells:
        sorted_dates = sorted(daily_sells.keys(), reverse=True)
        for date_str in sorted_dates:
            transactions = daily_sells[date_str]
            fmt_date = date_str[:4]+"-"+date_str[4:6]+"-"+date_str[6:]
            day_total_pnl = sum(t["realized_pnl"] for t in transactions)
            day_total_vol = sum(t["volume"] for t in transactions)
            day_pnl_cls = "positive" if day_total_pnl >= 0 else "negative"

            # 每一天的分组标题行
            daily_sell_rows += f"""<tr class="day-header">
                <td colspan="7">{fmt_date} &nbsp; 合计: {fmt_int(day_total_vol)}股 &nbsp; PnL: <span class="{day_pnl_cls}">{fmt_money(day_total_pnl)}</span></td>
            </tr>\n"""

            # 该天的每笔卖出
            for t in transactions:
                pnl_cls = "positive" if t["realized_pnl"] >= 0 else "negative"
                daily_sell_rows += f"""<tr>
                    <td>{t["name"]}</td>
                    <td>{t["sec_id"]}</td>
                    <td>{fmt_int(t["volume"])}</td>
                    <td>{fmt_money(t["price"])}</td>
                    <td>{fmt_money(t["buy_price"])}</td>
                    <td>{fmt_money(t["buy_amount"])}</td>
                    <td class="{pnl_cls}">{fmt_money(t["realized_pnl"])}</td>
                </tr>\n"""

    # 每日收益分布图 JavaScript（单独构建，避免大 f-string 中的 {} 冲突）
    dist_chart_data = str([d["dp"] for d in daily_chart])
    dist_chart_js = f"""
<script>
const rawPnl = {dist_chart_data};
const n = rawPnl.length;
const mean = rawPnl.reduce((a,b)=>a+b,0)/n;
const std = Math.sqrt(rawPnl.reduce((a,b)=>a+(b-mean)**2,0)/n);
const bins = Math.ceil(1 + 3.322 * Math.log(n));
const binMin = Math.min(...rawPnl);
const binMax = Math.max(...rawPnl);
const binWidth = (binMax - binMin) / bins;
const binLabels = [];
const binCounts = [];
for (let i = 0; i < bins; i++) {{
    const left = binMin + i * binWidth;
    const right = left + binWidth;
    binLabels.push((i === 0) ? '<' + Math.round(right).toLocaleString()
                              : (i === bins-1) ? '>' + Math.round(left).toLocaleString()
                                               : Math.round(left).toLocaleString() + '~' + Math.round(right).toLocaleString());
    let count = 0;
    for (const v of rawPnl) {{
        if (i === bins - 1) {{ if (v >= left && v <= right) count++; }}
        else {{ if (v >= left && v < right) count++; }}
    }}
    binCounts.push(count);
}}
const normalCurve = binLabels.map((_, i) => {{
    const x = binMin + (i + 0.5) * binWidth;
    const z = (x - mean) / std;
    const pdf = (1 / (std * Math.sqrt(2 * Math.PI))) * Math.exp(-0.5 * z * z);
    return pdf * n * binWidth;
}});

// 最近交易日标记
const latestPnl = rawPnl[rawPnl.length - 1];
const latestBinIdx = Math.min(bins - 1, Math.max(0, Math.floor((latestPnl - binMin) / binWidth)));
const latestLabel = binLabels[latestBinIdx];
// 最近交易日在正态曲线上的y值
const latestZ = (latestPnl - mean) / std;
const latestPdf = (1 / (std * Math.sqrt(2 * Math.PI))) * Math.exp(-0.5 * latestZ * latestZ);
const latestY = latestPdf * n * binWidth;
// 构建数据数组（正态曲线位置处标点）
const latestDotData = binLabels.map((_, i) => i === latestBinIdx ? latestY : null);

new Chart(document.getElementById('distChart').getContext('2d'), {{
    type: 'bar',
    data: {{
        labels: binLabels,
        datasets: [{{
            label: '频数',
            data: binCounts,
            backgroundColor: 'rgba(59,130,246,0.5)',
            borderColor: '#3b82f6',
            borderWidth: 1,
            order: 2,
            yAxisID: 'y',
        }},
        {{
            label: '正态拟合',
            data: normalCurve,
            type: 'line',
            borderColor: '#22c55e',
            backgroundColor: 'rgba(34,197,94,0.1)',
            fill: true,
            tension: 0.4,
            pointRadius: 0,
            borderWidth: 2,
            order: 1,
            yAxisID: 'y',
        }},
        {{
            label: '最近交易日',
            data: latestDotData,
            type: 'bar',
            backgroundColor: 'rgba(245,158,11,0.6)',
            borderColor: '#f59e0b',
            borderWidth: 0,
            pointRadius: 6,
            order: 0,
            yAxisID: 'y',
        }},
        {{
            label: '最新·标签',
            data: binLabels.map((_, i) => i === latestBinIdx ? latestY : null),
            type: 'scatter',
            backgroundColor: '#f59e0b',
            borderColor: '#f59e0b',
            pointRadius: 8,
            pointBackgroundColor: '#f59e0b',
            pointBorderColor: '#000',
            pointBorderWidth: 2,
            order: 0,
            yAxisID: 'y',
        }}]
    }},
    options: {{
        responsive: true,
        interaction: {{ mode: 'index', intersect: false }},
        plugins: {{
            legend: {{ labels: {{ color: '#888', font: {{ size: 12 }} }} }},
            tooltip: {{ callbacks: {{ label: function(ctx) {{
                if (ctx.dataset.label === '\\u9891\\u6570') return ctx.parsed.y + ' \\u5929';
                return ctx.parsed.y.toFixed(2);
            }} }} }}
        }},
        scales: {{
            x: {{ ticks: {{ color: '#888', maxRotation: 45 }}, grid: {{ color: 'rgba(255,255,255,0.05)' }} }},
            y: {{ beginAtZero: true, ticks: {{ color: '#888', stepSize: 1 }}, grid: {{ color: 'rgba(255,255,255,0.05)' }} }}
        }}
    }}
}});
</script>"""

    # 累计曲线图数据
    cum_labels = str([d["d"] for d in daily_chart])
    cum_data = str([d["p"] for d in daily_chart])
    daily_pnl_labels = str([d["d"] for d in daily_chart])
    daily_pnl_data = str([d["dp"] for d in daily_chart])

    html = f"""<!DOCTYPE html>
<html lang="zh-CN"><head><meta charset="utf-8">
<title>已实现收益</title>
<script src="https://cdn.jsdelivr.net/npm/chart.js@4"></script>
{css}</head><body>
{nav}{title}{subtitle}{metrics}

<!-- 累计收益曲线 -->
<div style="background: var(--card-bg); border: 1px solid var(--border); border-radius: 10px; padding: 20px; margin-bottom: 24px;">
    <div class="section-title">累计已实现收益曲线</div>
    <canvas id="pnlChart" height="80"></canvas>
</div>

<script>
const ctx = document.getElementById('pnlChart').getContext('2d');
new Chart(ctx, {{
    type: 'line',
    data: {{
        labels: {cum_labels},
        datasets: [{{
            label: '累计收益',
            data: {cum_data},
            borderColor: '#22c55e',
            backgroundColor: 'rgba(34,197,94,0.1)',
            fill: true,
            tension: 0.3,
            pointRadius: 0,
            borderWidth: 2,
        }}]
    }},
    options: {{
        responsive: true,
        plugins: {{ legend: {{ display: false }} }},
        scales: {{
            x: {{ ticks: {{ color: '#888', maxTicksLimit: 20 }}, grid: {{ color: 'rgba(255,255,255,0.05)' }} }},
            y: {{ ticks: {{ color: '#888', callback: function(v) {{ return v.toLocaleString(); }} }}, grid: {{ color: 'rgba(255,255,255,0.05)' }} }}
        }}
    }}
}});
</script>

<!-- 每日收益柱状图 -->
<div style="background: var(--card-bg); border: 1px solid var(--border); border-radius: 10px; padding: 20px; margin-bottom: 24px;">
    <div class="section-title">每日已实现收益</div>
    <canvas id="dailyPnlBarChart" height="80"></canvas>
</div>

<script>
const ctx2 = document.getElementById('dailyPnlBarChart').getContext('2d');
new Chart(ctx2, {{
    type: 'bar',
    data: {{
        labels: {daily_pnl_labels},
        datasets: [{{
            label: '每日收益',
            data: {daily_pnl_data},
            backgroundColor: {daily_pnl_data}.map(v => v >= 0 ? 'rgba(34,197,94,0.6)' : 'rgba(239,68,68,0.6)'),
            borderColor: {daily_pnl_data}.map(v => v >= 0 ? '#22c55e' : '#ef4444'),
            borderWidth: 1,
        }}]
    }},
    options: {{
        responsive: true,
        plugins: {{ legend: {{ display: false }} }},
        scales: {{
            x: {{ ticks: {{ color: '#888', maxTicksLimit: 20 }}, grid: {{ display: false }} }},
            y: {{ ticks: {{ color: '#888', callback: function(v) {{ return v.toLocaleString(); }} }}, grid: {{ color: 'rgba(255,255,255,0.05)' }} }}
        }}
    }}
}});
</script>

<!-- 每日收益分布图 -->
<div style="background: var(--card-bg); border: 1px solid var(--border); border-radius: 10px; padding: 20px; margin-bottom: 24px;">
    <div class="section-title">每日已实现收益分布</div>
    <div style="font-size: 13px; color: var(--text-dim); margin-bottom: 12px;">
        频数分布 + 正态拟合曲线（均值={fmt_money(avg_daily_pnl)}，标准差={fmt_money(_std)}，最近交易日={fmt_money(daily_chart[-1]["dp"]) if daily_chart else 0}）
    </div>
    <canvas id="distChart" height="80"></canvas>
</div>

{dist_chart_js}

<div style="background: var(--card-bg); border: 1px solid var(--border); border-radius: 10px; padding: 20px;">
{table}
</div>

<!-- 按日收益汇总（简洁版） -->
<div style="background: var(--card-bg); border: 1px solid var(--border); border-radius: 10px; padding: 20px; margin-top: 24px;">
    <div class="section-title">按日收益汇总</div>
    <div style="overflow-x: auto; max-height: 400px; overflow-y: auto;">
    <table class="data-table">
        <thead><tr>
            <th>日期</th><th>当日已实现收益</th><th>累计收益</th>
        </tr></thead>
        <tbody>
        {daily_rows_str}
        </tbody>
    </table></div>
</div>

<!-- 逐笔卖出流水 — 按天详情 -->
<div style="background: var(--card-bg); border: 1px solid var(--border); border-radius: 10px; padding: 20px; margin-top: 24px;">
    <div class="section-title">卖出流水 — 按天明细</div>
    <div style="overflow-x: auto; max-height: 600px; overflow-y: auto;">
    <table class="data-table">
        <thead><tr>
            <th>名称</th><th>代码</th><th>卖出量</th><th>卖出价</th><th>买入成本价</th><th>买入金额</th><th>已实现盈亏</th>
        </tr></thead>
        <tbody>
        {daily_sell_rows}
        </tbody>
    </table></div>
</div>
{selective_notice}
</body></html>"""
    return html


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    html = build_realized_pnl_html()
    output_path = os.path.join(os.path.dirname(__file__), "realized_pnl.html")
    with open(output_path, "w", encoding="utf-8") as f:
        f.write(html)
    print(f"已生成: {output_path}")
    print(f"总已实现收益: ... (请查看页面)")
