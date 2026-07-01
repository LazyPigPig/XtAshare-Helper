# -*- coding: utf-8 -*-
"""
持仓波动率视图

显示当前持仓标的不同周期（半年/一年/三年）的年化波动率，
按一年波动率降序排列。

数据源：
- 持仓数据：C:\fileexportqmt\position\ （每日持仓文件中的 MarketPrice）
- 通过每日持仓文件重建各标的的价格时间序列（无需 xtdata）
"""
import csv
import logging
import math
import os
import re
from collections import defaultdict
from datetime import datetime

import numpy as np
import pandas as pd

logger = logging.getLogger(__name__)

POSITION_DIR = r"C:\fileexportqmt\position"
ETF_DATA_DIR = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
    "xtquant", "data", "etf_daily"
)
RESEARCH_DIR = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
    "xtquant", "research"
)
WATCHLIST_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "watchlist_config.json")


def to_etf_filename(sec_id: int) -> str:
    """将 SecurityID 转为 ETF 数据文件名"""
    sid = str(sec_id)
    if sid.startswith("15") or sid.startswith("16"):
        return f"{sid}.SZ_1d.csv"
    elif sid.startswith("0"):
        return f"{sid}.SZ_1d.csv"
    else:
        return f"{sid}.SH_1d.csv"


def read_csv_prices(sec_id: int) -> list[float] | None:
    """从本地缓存的 ETF CSV 读取前复权收盘价"""
    if not os.path.isdir(ETF_DATA_DIR):
        return None
    filename = to_etf_filename(sec_id)
    filepath = os.path.join(ETF_DATA_DIR, filename)
    if not os.path.exists(filepath):
        return None
    try:
        df = pd.read_csv(filepath, encoding="utf-8-sig")
        # 按时间排序
        df = df.sort_values("time")
        prices = df["close"].dropna().tolist()
        return [float(p) for p in prices]
    except Exception as e:
        logger.debug(f"读取 {filepath} 失败: {e}")
        return None


def shorten_name(name):
    name = re.sub(r'LOF$', '', name).strip()
    m = re.search(r'ETF', name)
    if m:
        name = name[:m.start()].strip()
    return name


def get_latest_position():
    """获取最新持仓数据"""
    if not os.path.isdir(POSITION_DIR):
        return []
    files = sorted(f for f in os.listdir(POSITION_DIR) if f.endswith("_position.csv"))
    if not files:
        return []
    latest = files[-1]
    positions = []
    with open(os.path.join(POSITION_DIR, latest), "r", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        for row in reader:
            vol = int(float(row.get("VolumeTotal", 0)))
            if vol <= 0:
                continue
            sid = int(float(row.get("SecurityID", 0)))
            positions.append({
                "sec_id": sid,
                "name": shorten_name(row.get("SecurityName", "")),
                "volume": vol,
                "cost": float(row.get("Cost", 0)),
                "price": float(row.get("MarketPrice", 0)),
                "market_value": float(row.get("MarketValue", 0)),
                "date": row.get("TradingDay", ""),
            })
    return positions


def build_price_series_from_positions():
    """
    从每日持仓文件重建各标的的价格时间序列
    遍历所有持仓文件，对每天每只持有标的记录其 MarketPrice
    """
    if not os.path.isdir(POSITION_DIR):
        return {}

    files = sorted(f for f in os.listdir(POSITION_DIR) if f.endswith("_position.csv"))
    series = defaultdict(list)

    for filename in files:
        date_str = filename.replace("_position.csv", "")
        filepath = os.path.join(POSITION_DIR, filename)
        try:
            with open(filepath, "r", encoding="utf-8-sig") as f:
                reader = csv.DictReader(f)
                for row in reader:
                    sid = int(float(row.get("SecurityID", 0)))
                    price = float(row.get("MarketPrice", 0))
                    name = row.get("SecurityName", "")
                    if price > 0:
                        series[sid].append({
                            "date": date_str,
                            "price": price,
                            "name": shorten_name(name),
                        })
        except Exception:
            continue

    for sid in series:
        series[sid].sort(key=lambda x: x["date"])

    return dict(series)


def prices_from_series(series):
    return [s["price"] for s in series]


def calc_volatility(prices, period_days):
    if len(prices) < period_days + 5:
        return None
    recent = prices[-(period_days + 1):]
    returns = [(recent[i] - recent[i - 1]) / recent[i - 1] for i in range(1, len(recent))]
    if len(returns) < 5:
        return None
    std = np.std(returns, ddof=1)
    annualized = std * math.sqrt(242)
    return round(annualized * 100, 2)


def load_research_csv(filename):
    """加载 research 目录下的行业/全市场波动率 CSV"""
    filepath = os.path.join(RESEARCH_DIR, filename)
    if not os.path.exists(filepath):
        return None
    try:
        df = pd.read_csv(filepath, encoding="utf-8-sig")
        # 清理第一列（无名的索引列）
        df = df.loc[:, ~df.columns.str.contains("^Unnamed")]
        return df
    except Exception as e:
        logger.warning(f"加载 {filename} 失败: {e}")
        return None


def build_research_table_html(df, title, sort_col="vol_1y", vol_cols=None, table_id="researchTable"):
    """生成 research 波动率表格 HTML"""
    if df is None or df.empty:
        return f'<div style="background:var(--card-bg);border:1px solid var(--border);border-radius:10px;padding:20px;margin-top:24px;"><div style="color:var(--text-dim);">{title}数据不可用</div></div>'

    if vol_cols is None:
        vol_cols = ["vol_20d_recent", "vol_60d_recent", "vol_1y", "vol_3y", "vol_5y"]

    # 按指定列排序
    if sort_col in df.columns:
        df = df.sort_values(sort_col, ascending=False)

    # 按 vol_1y 着色
    def vol_class(v):
        if pd.isna(v):
            return ""
        return "high-vol" if v > 0.30 else ("mid-vol" if v > 0.20 else "low-vol")

    col_labels = {
        "vol_20d_recent": "近20日",
        "vol_60d_recent": "近60日",
        "vol_60d_long": "60日长",
        "vol_1y": "一年",
        "vol_3y": "三年",
        "vol_5y": "五年",
        "vol_ratio": "波动比",
    }

    # 表头（支持排序）
    header_parts = ['<th>代码</th><th>名称</th>']
    for idx, c in enumerate(vol_cols):
        label = col_labels.get(c, c)
        col_idx = idx + 2  # +2 because col 0=code, col 1=name
        header_parts.append(f'<th onclick="sortTable(\'{table_id}\', {col_idx})" style="cursor:pointer;">{label} <span class="sort-icon"></span></th>')
    header_html = "".join(header_parts)

    rows = []
    for _, r in df.iterrows():
        code = str(r.get("code", ""))
        name = str(r.get("name", ""))
        vol_html = f'<td>{code}</td><td>{name}</td>'
        for c in vol_cols:
            v = r.get(c)
            if pd.isna(v):
                vol_html += '<td data-sort="-999">-</td>'
            else:
                pct = v * 100
                cls = vol_class(v)
                vol_html += f'<td class="{cls}" data-sort="{pct:.1f}">{pct:.1f}%</td>'
        rows.append(f"<tr>{vol_html}</tr>")

    return f"""<div style="background:var(--card-bg);border:1px solid var(--border);border-radius:10px;padding:20px;margin-top:24px;">
    <div class="section-title">{title}</div>
    <div style="overflow-x:auto;max-height:500px;overflow-y:auto;">
    <table class="data-table" id="{table_id}">
        <thead><tr>{header_html}</tr></thead>
        <tbody>{"".join(rows)}</tbody>
    </table></div></div>"""


# ════════════════════════════════════════════════════════════════
#  自选波动率
# ════════════════════════════════════════════════════════════════

def load_watchlist():
    """加载自选列表"""
    if not os.path.exists(WATCHLIST_PATH):
        return []
    try:
        import json
        with open(WATCHLIST_PATH, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return []


def save_watchlist(codes):
    """保存自选列表"""
    import json
    with open(WATCHLIST_PATH, "w", encoding="utf-8") as f:
        json.dump(codes, f, ensure_ascii=False, indent=2)


def add_watchlist_code(code):
    """添加自选代码"""
    codes = load_watchlist()
    code = code.strip().upper()
    if code and code not in codes:
        codes.append(code)
        save_watchlist(codes)
    return codes


def remove_watchlist_code(code):
    """移除自选代码"""
    codes = load_watchlist()
    code = code.strip().upper()
    if code in codes:
        codes.remove(code)
        save_watchlist(codes)
    return codes


def build_watchlist_table_html():
    """生成自选波动率表格 HTML"""
    import json

    codes = load_watchlist()

    # 始终显示输入框，空列表时也显示
    input_html = """
<div style="background:var(--card-bg);border:1px solid var(--border);border-radius:10px;padding:20px;margin-bottom:24px;">
    <div class="section-title">自选波动率</div>
    <div style="display:flex;gap:8px;margin-bottom:12px;">
        <input id="watchlistInput" type="text" placeholder="输入代码如 515880.SH" style="flex:1;background:#0f1117;border:1px solid var(--border);border-radius:6px;padding:8px 12px;color:var(--text);font-size:13px;" onkeydown="if(event.key==='Enter') addWatchlist()">
        <button onclick="addWatchlist()" style="background:var(--blue);border:none;border-radius:6px;padding:8px 16px;color:white;font-weight:600;cursor:pointer;font-size:13px;">添加</button>
    </div>"""

    if not codes:
        # 空列表时只展示输入框
        return input_html + """
    <div style="font-size:13px;color:var(--text-dim);padding:12px 0;">尚未添加自选标的，在上方输入代码后点击添加</div>
</div>
<script>
function addWatchlist() {
    const input = document.getElementById('watchlistInput');
    const code = input.value.trim().toUpperCase();
    if (!code) return;
    window.location.href = '/watchlist-add?code=' + encodeURIComponent(code);
}
</script>"""

    # 加载两个 research CSV 作为查找表
    ind_df = load_research_csv("etf_industry_volatility_ranking.csv")
    eq_df = load_research_csv("etf_equity_volatility_ranking.csv")

    # 合并成 dict: code -> {name, vol_*}
    lookup = {}
    for df in [ind_df, eq_df]:
        if df is not None:
            for _, r in df.iterrows():
                code = r.get("code", "")
                if code:
                    lookup[code] = r.to_dict()

    vol_cols = ["vol_20d_recent", "vol_60d_recent", "vol_1y", "vol_3y", "vol_5y"]
    col_labels = {"vol_20d_recent": "近20日", "vol_60d_recent": "近60日", "vol_1y": "一年", "vol_3y": "三年", "vol_5y": "五年"}

    def vol_class(v):
        if pd.isna(v):
            return ""
        return "high-vol" if v > 0.30 else ("mid-vol" if v > 0.20 else "low-vol")

    # 表头（含排序）
    header_parts = ['<th>代码</th><th>名称</th>']
    for idx, c in enumerate(vol_cols):
        label = col_labels.get(c, c)
        col_idx = idx + 2  # +2 because col 0=code, col 1=name
        header_parts.append(f'<th onclick="sortTable(\'watchlistTable\', {col_idx})" style="cursor:pointer;">{label} <span class="sort-icon"></span></th>')
    header_html = "".join(header_parts)

    # 行
    rows = []
    for code in codes:
        info = lookup.get(code, {})
        name = info.get("name", code) if info else code
        vol_html = f'<td>{code}</td><td>{name}</td>'
        has_data = False
        for c in vol_cols:
            v = info.get(c) if info else None
            if pd.isna(v):
                vol_html += '<td data-sort="-999">-</td>'
            else:
                has_data = True
                pct = v * 100
                cls = vol_class(v)
                vol_html += f'<td class="{cls}" data-sort="{pct:.1f}">{pct:.1f}%</td>'
        rows.append(f"<tr>{vol_html}</tr>")

    remove_js = json.dumps(codes)
    sq = chr(39)
    remove_links = " ".join(f'<a href="/watchlist-remove?code={c}" style="color:var(--orange);text-decoration:none;margin-right:8px;" onclick="return confirm({sq}确认移除 {c}？{sq})">{c}</a>' for c in codes)

    return f"""
<div style="background:var(--card-bg);border:1px solid var(--border);border-radius:10px;padding:20px;margin-bottom:24px;">
    <div class="section-title">自选波动率</div>
    <div style="display:flex;gap:8px;margin-bottom:12px;">
        <input id="watchlistInput" type="text" placeholder="输入代码如 515880.SH" style="flex:1;background:#0f1117;border:1px solid var(--border);border-radius:6px;padding:8px 12px;color:var(--text);font-size:13px;" onkeydown="if(event.key==='Enter') addWatchlist()">
        <button onclick="addWatchlist()" style="background:var(--blue);border:none;border-radius:6px;padding:8px 16px;color:white;font-weight:600;cursor:pointer;font-size:13px;">添加</button>
    </div>
    <div style="overflow-x:auto;max-height:500px;overflow-y:auto;">
    <table class="data-table" id="watchlistTable">
        <thead><tr>{header_html}</tr></thead>
        <tbody>{"".join(rows)}</tbody>
    </table></div>
    <div style="margin-top:8px;font-size:12px;color:var(--text-dim);">
        点击代码从自选移除: {remove_links}
    </div>
</div>

<script>
function addWatchlist() {{
    const input = document.getElementById('watchlistInput');
    const code = input.value.trim().toUpperCase();
    if (!code) return;
    window.location.href = '/watchlist-add?code=' + encodeURIComponent(code);
}}
</script>"""


def build_volatility_html():
    positions = get_latest_position()
    if not positions:
        return "<html><body><h2>无持仓数据</h2></body></html>"

    all_series = build_price_series_from_positions()
    held_ids = {p["sec_id"] for p in positions}
    name_map = {p["sec_id"]: p["name"] for p in positions}
    current_date = positions[0]["date"]
    date_fmt = f"{current_date[:4]}-{current_date[4:6]}-{current_date[6:]}"

    results = []
    for sec_id in held_ids:
        name = name_map.get(sec_id, str(sec_id))

        # 优先从本地缓存的 ETF CSV 读取（有前复权数据，历史更久）
        prices = read_csv_prices(sec_id)

        # 若无可用的 CSV 数据，回退到持仓文件价格序列
        if prices is None or len(prices) < 100:
            if sec_id in all_series:
                price_series = all_series[sec_id]
                prices = [s["price"] for s in price_series]

        vol_6m = calc_volatility(prices, 120) if prices else None
        vol_1y = calc_volatility(prices, 242) if prices else None
        vol_3y = calc_volatility(prices, 726) if prices else None
        data_days = len(prices) if prices else 0

        results.append({
            "sec_id": sec_id,
            "name": name,
            "vol_6m": vol_6m,
            "vol_1y": vol_1y,
            "vol_3y": vol_3y,
            "data_days": data_days,
        })

    results.sort(key=lambda r: r["vol_1y"] if r["vol_1y"] is not None else -1, reverse=True)

    valid_1y = [r["vol_1y"] for r in results if r["vol_1y"] is not None]
    avg_vol = sum(valid_1y) / len(valid_1y) if valid_1y else 0
    max_vol = max(valid_1y) if valid_1y else 0
    min_vol = min(valid_1y) if valid_1y else 0

    rows = []
    for r in results:
        v6 = f"{r['vol_6m']:.1f}%" if r["vol_6m"] is not None else "-"
        v1 = f"{r['vol_1y']:.1f}%" if r["vol_1y"] is not None else "-"
        v3 = f"{r['vol_3y']:.1f}%" if r["vol_3y"] is not None else "-"
        v6_raw = f"{r['vol_6m']:.1f}" if r["vol_6m"] is not None else "-999"
        v1_raw = f"{r['vol_1y']:.1f}" if r["vol_1y"] is not None else "-999"
        v3_raw = f"{r['vol_3y']:.1f}" if r["vol_3y"] is not None else "-999"
        v1_val = r["vol_1y"] if r["vol_1y"] is not None else 0
        v1_cls = "high-vol" if v1_val > 30 else ("mid-vol" if v1_val > 20 else "low-vol")
        rows.append(f"""<tr>
            <td>{r["name"]}</td>
            <td>{r["sec_id"]}</td>
            <td class="{v1_cls}" data-sort="{v6_raw}">{v6}</td>
            <td class="{v1_cls}" style="font-weight:700;" data-sort="{v1_raw}">{v1}</td>
            <td data-sort="{v3_raw}">{v3}</td>
            <td style="color:var(--text-dim);" data-sort="{r['data_days']}">{r["data_days"]}天</td>
        </tr>""")

    table_rows = "\n".join(rows)

    css = """
    <style>
        :root { --bg:#0f1117; --card-bg:#1a1d27; --border:#2a2e3b; --text:#e0e0e0; --text-dim:#888; --green:#22c55e; --red:#ef4444; --blue:#3b82f6; --orange:#f59e0b; }
        * { margin:0; padding:0; box-sizing:border-box; }
        body { font-family:-apple-system,'Segoe UI',sans-serif; background:var(--bg); color:var(--text); padding:24px; }
        .page-title { font-size:22px; font-weight:700; margin-bottom:4px; }
        .page-subtitle { color:var(--text-dim); font-size:13px; margin-bottom:24px; }
        .section-title { font-size:16px; font-weight:600; margin:24px 0 12px; }
        .nav-link { display:inline-block; margin-bottom:16px; color:var(--blue); text-decoration:none; font-size:13px; }
        .nav-link:hover { text-decoration:underline; }
        .data-table { width:100%; border-collapse:collapse; font-size:13px; }
        .data-table th { background:#1a1d27; color:var(--text-dim); padding:10px 12px; text-align:right; font-weight:500; border-bottom:1px solid var(--border); position:sticky; top:0; user-select:none; }
        .data-table th:hover { color:var(--text); }
        .data-table th:first-child { text-align:left; }
        .data-table td { padding:8px 12px; text-align:right; border-bottom:1px solid #1a1d27; }
        .data-table td:first-child { text-align:left; }
        .data-table tr:hover { background:rgba(59,130,246,0.05); }
        .high-vol { color:var(--red); }
        .mid-vol { color:var(--orange); }
        .low-vol { color:var(--green); }
        .metrics-grid { display:grid; grid-template-columns:repeat(auto-fit,minmax(160px,1fr)); gap:16px; margin-bottom:24px; }
        .metric-card { background:var(--card-bg); border:1px solid var(--border); border-radius:10px; padding:16px; }
        .metric-label { font-size:12px; color:var(--text-dim); margin-bottom:6px; }
        .metric-value { font-size:24px; font-weight:700; }
        .neutral { color:var(--blue); }
    </style>"""

    nav = '<a href="/" class="nav-link">← 返回首页</a>'

    html = f"""<!DOCTYPE html>
<html lang="zh-CN"><head><meta charset="utf-8">
<title>持仓波动率</title>
{css}</head><body>
{nav}
<div class="page-title">持仓波动率分析</div>
<div class="page-subtitle">基于每日持仓 MarketPrice 重建价格序列计算年化波动率 | {date_fmt}</div>

<!-- 自选波动率 -->
{build_watchlist_table_html()}

<div class="metrics-grid">
    <div class="metric-card"><div class="metric-label">持仓品种数</div><div class="metric-value neutral">{len(results)}</div></div>
    <div class="metric-card"><div class="metric-label">平均年化波动率(1Y)</div><div class="metric-value" style="color:var(--orange)">{avg_vol:.1f}%</div></div>
    <div class="metric-card"><div class="metric-label">最高波动(1Y)</div><div class="metric-value negative">{max_vol:.1f}%</div></div>
    <div class="metric-card"><div class="metric-label">最低波动(1Y)</div><div class="metric-value positive">{min_vol:.1f}%</div></div>
</div>

<div style="background:var(--card-bg);border:1px solid var(--border);border-radius:10px;padding:20px;">
    <div class="section-title">各标的波动率（按一年波动率降序）</div>
    <div style="overflow-x:auto;">
    <table class="data-table" id="volTable">
        <thead><tr>
            <th>名称</th><th>代码</th>
            <th onclick="sortTable('volTable', 2)" style="cursor:pointer;">半年波动 <span class="sort-icon"></span></th>
            <th onclick="sortTable('volTable', 3)" style="cursor:pointer;">一年波动 <span class="sort-icon"></span></th>
            <th onclick="sortTable('volTable', 4)" style="cursor:pointer;">三年波动 <span class="sort-icon"></span></th>
            <th>数据天数</th>
        </tr></thead>
        <tbody>
        {table_rows}
        </tbody>
    </table>
    <div style="margin-top:12px;font-size:12px;color:var(--text-dim);display:flex;gap:20px;">
        <span><span style="color:var(--red);">●</span> 高(&gt;30%)</span>
        <span><span style="color:var(--orange);">●</span> 中(20~30%)</span>
        <span><span style="color:var(--green);">●</span> 低(&lt;20%)</span>
    </div>
</div>

<!-- 行业波动率排名 -->
{build_research_table_html(load_research_csv("etf_industry_volatility_ranking.csv"), "行业波动率排名", sort_col="vol_1y", table_id="industryTable")}

<!-- 全市场波动率排名 -->
{build_research_table_html(load_research_csv("etf_equity_volatility_ranking.csv"), "全市场波动率排名", sort_col="vol_1y", table_id="equityTable")}

<script>
// 通用表格排序
let sortDir = {{}}; // tableId -> [[dir, dir, ...], ...]
function sortTable(tblId, col) {{
    const table = document.getElementById(tblId);
    if (!table) return;
    const tbody = table.querySelector('tbody');
    const rows = Array.from(tbody.querySelectorAll('tr'));
    if (!sortDir[tblId]) sortDir[tblId] = [];
    if (sortDir[tblId][col] === undefined) sortDir[tblId][col] = -1;
    sortDir[tblId][col] = -sortDir[tblId][col];
    const dir = sortDir[tblId][col];
    rows.sort((a, b) => {{
        const va = parseFloat(a.cells[col].getAttribute('data-sort') || '-999');
        const vb = parseFloat(b.cells[col].getAttribute('data-sort') || '-999');
        return dir * (va - vb);
    }});
    rows.forEach(r => tbody.appendChild(r));
    // 更新图标
    table.querySelectorAll('.sort-icon').forEach((el, i) => {{
        const cols = {{}};
        table.querySelectorAll('thead th').forEach((th, idx) => {{
            if (th.hasAttribute('onclick')) cols[idx] = idx;
        }});
        if (i + 1 === col) el.textContent = dir === 1 ? ' ▲' : ' ▼';
        else el.textContent = '';
    }});
}}
// 兼容旧版 volTable 排序
function oldSort(col) {{ sortTable('volTable', col); }}
window.onload = function() {{ sortTable('volTable', 3); }}; // 默认按一年波动降序
</script>

</body></html>"""

    return html


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    html = build_volatility_html()
    out = os.path.join(os.path.dirname(__file__), "volatility.html")
    with open(out, "w", encoding="utf-8") as f:
        f.write(html)
    print(f"已生成: {out}")
