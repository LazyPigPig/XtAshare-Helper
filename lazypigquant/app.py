"""
lazypigquant - Web 看板服务（简化版）
Flask 应用，提供：
  - /          首页
  - /report    收益曲线报告
  - /flow      净买卖统计报告
  - /refresh   重新计算并刷新报告
  - /api/summary  JSON 概要接口
"""

import os
import sys
import subprocess
import json
import threading
from datetime import datetime

from flask import Flask, jsonify, abort, request, redirect, request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from pnl_engine import calc_daily_pnl_by_stock, shorten_name, get_prev_trading_day

BASE_DIR = os.path.dirname(os.path.abspath(__file__))

app = Flask(__name__)

# 刷新锁：防止多个请求同时触发脚本执行互相干扰
_refresh_lock = threading.Lock()
_PYTHON = r"C:\ProgramData\miniconda3\envs\ashare\python.exe"


# ============================================================
# 工具函数
# ============================================================

def run_script(script_name):
    """执行子脚本，返回 (success, output)。
    先尝试 in-process exec，失败时回退到 subprocess。
    """
    script_path = os.path.join(BASE_DIR, script_name)
    if not os.path.exists(script_path):
        return False, "脚本不存在: " + script_name
    try:
        import io, contextlib, traceback
        stdout_buf = io.StringIO()
        stderr_buf = io.StringIO()
        old_cwd = os.getcwd()
        try:
            os.chdir(BASE_DIR)
            # 用独立的 __dict__ 避免污染主进程全局变量
            ns = {"__name__": "__main__", "__file__": script_path}
            with open(script_path, "r", encoding="utf-8") as f:
                code = f.read()
            with contextlib.redirect_stdout(stdout_buf), contextlib.redirect_stderr(stderr_buf):
                exec(compile(code, script_path, "exec"), ns)
            output = stdout_buf.getvalue() + "\n" + stderr_buf.getvalue()
            return True, output
        except SystemExit as e:
            output = stdout_buf.getvalue() + "\n" + stderr_buf.getvalue()
            return (e.code == 0 or e.code is None), output + "\n[exit " + str(e.code) + "]"
        except Exception:
            output = stdout_buf.getvalue() + "\n" + stderr_buf.getvalue()
            output += "\n" + traceback.format_exc()
            return False, output
        finally:
            os.chdir(old_cwd)
    except Exception as e:
        return False, str(e)


def read_html(report_type="pnl"):
    if report_type == "pnl":
        path = os.path.join(BASE_DIR, "report.html")
    elif report_type == "flow":
        path = os.path.join(BASE_DIR, "flow_report.html")
    else:
        path = os.path.join(BASE_DIR, "report.html")
    if not os.path.exists(path):
        return None
    with open(path, "r", encoding="utf-8") as f:
        return f.read()


def _fmt_int(v):
    try:
        return "{:,.0f}".format(float(v))
    except Exception:
        return str(v)


def _fmt_pct(v):
    try:
        return "{:.2f}%".format(float(v))
    except Exception:
        return str(v)


def get_pnl_summary():
    import pandas as pd
    import json

    csv_path = os.path.join(BASE_DIR, "pnl_series.csv")
    if not os.path.exists(csv_path):
        return None
    df = pd.read_csv(csv_path)
    if len(df) == 0:
        return None

    # 读取起始 PnL
    cfg_path = os.path.join(BASE_DIR, "selective_config.json")
    start_pnl = 0
    try:
        with open(cfg_path, "r", encoding="utf-8") as f:
            raw = json.load(f)
            start_pnl = float(raw.get("_start_pnl", 0))
    except Exception:
        pass

    total_return = df['return_pct'].iloc[-1] if 'return_pct' in df.columns else 0
    max_dd = df['drawdown'].min() if 'drawdown' in df.columns else 0
    cum_pnl = df['cum_pnl'].iloc[-1] if 'cum_pnl' in df.columns else 0
    cum_pnl = float(cum_pnl) + start_pnl
    return {
        "cum_pnl": float(cum_pnl),
        "cum_pnl_str": _fmt_int(cum_pnl),
        "total_return": float(total_return),
        "total_return_str": _fmt_pct(total_return),
        "max_drawdown": float(max_dd),
        "max_drawdown_str": _fmt_pct(max_dd),
        "latest_date": str(df['date'].iloc[-1]) if 'date' in df.columns else "",
        "total_days": int(len(df)),
    }


def get_flow_summary():
    import pandas as pd
    csv_path = os.path.join(BASE_DIR, "daily_flow.csv")
    if not os.path.exists(csv_path):
        return None
    df = pd.read_csv(csv_path)
    if len(df) == 0:
        return None
    total_net = df['net_flow'].sum()
    return {
        "total_buy": float(df['buy_amount'].sum()),
        "total_buy_str": _fmt_int(df['buy_amount'].sum()),
        "total_sell": float(df['sell_amount'].sum()),
        "total_sell_str": _fmt_int(df['sell_amount'].sum()),
        "total_net": float(total_net),
        "total_net_str": _fmt_int(total_net),
        "total_trades": int(df['total_count'].sum()),
        "latest_date": str(df['date'].iloc[-1]) if len(df) > 0 and 'date' in df.columns else "",
        "total_days": int(len(df)),
    }


def get_today_pnl():
    """读取 pnl_series.csv 最后一行（最新交易日）的数据"""
    import pandas as pd
    csv_path = os.path.join(BASE_DIR, "pnl_series.csv")
    if not os.path.exists(csv_path):
        return None
    df = pd.read_csv(csv_path)
    if len(df) == 0:
        return None
    row = df.iloc[-1]
    total_pnl = float(row.get("total_pnl", 0))
    daily_ret = float(row.get("daily_return", 0))
    hold_pnl = float(row.get("hold_pnl", 0))
    trade_pnl = float(row.get("trade_pnl", 0))
    fee = float(row.get("trade_fee", 0))
    trade_count = int(row.get("trade_count", 0))
    return {
        "date": str(row.get("date", "")),
        "total_pnl": total_pnl,
        "total_pnl_str": _fmt_int(total_pnl),
        "daily_return": daily_ret,
        "daily_return_str": _fmt_pct(daily_ret),
        "hold_pnl": hold_pnl,
        "hold_pnl_str": _fmt_int(hold_pnl),
        "trade_pnl": trade_pnl,
        "trade_pnl_str": _fmt_int(trade_pnl),
        "fee": fee,
        "fee_str": _fmt_int(fee),
        "trade_count": trade_count,
    }


# ============================================================
# 首页 HTML（纯 Python 拼接，无模板引擎）
# ============================================================

def build_index_html():
    summary_pnl = get_pnl_summary()
    summary_flow = get_flow_summary()

    # 累计盈亏
    if summary_pnl:
        cum_val = summary_pnl["cum_pnl"]
        cum_str = summary_pnl["cum_pnl_str"]
        cum_cls = "positive" if cum_val >= 0 else "negative"
    else:
        cum_str = "-"
        cum_cls = ""

    # 总收益率
    if summary_pnl:
        ret_val = summary_pnl["total_return"]
        ret_str = summary_pnl["total_return_str"]
        ret_cls = "positive" if ret_val >= 0 else "negative"
    else:
        ret_str = "-"
        ret_cls = ""

    # 最大回撤
    dd_str = summary_pnl["max_drawdown_str"] if summary_pnl else "-"

    # 净买卖
    if summary_flow:
        net_val = summary_flow["total_net"]
        net_str = summary_flow["total_net_str"]
        net_cls = "positive" if net_val >= 0 else "negative"
    else:
        net_str = "-"
        net_cls = ""

    days_str = str(summary_pnl["total_days"]) + " 天" if summary_pnl else "-"
    latest_date = summary_pnl["latest_date"] if summary_pnl else "-"

    # 今日表现
    today = get_today_pnl()
    if today:
        t_total = today["total_pnl"]
        t_total_str = today["total_pnl_str"]
        t_total_cls = "positive" if t_total >= 0 else "negative"
        t_ret = today["daily_return"]
        t_ret_str = today["daily_return_str"]
        t_ret_cls = "positive" if t_ret >= 0 else "negative"
        t_hold = today["hold_pnl"]
        t_hold_str = today["hold_pnl_str"]
        t_hold_cls = "positive" if t_hold >= 0 else "negative"
        t_trade = today["trade_pnl"]
        t_trade_str = today["trade_pnl_str"]
        t_trade_cls = "positive" if t_trade >= 0 else "negative"
        t_fee_str = today["fee_str"]
        t_count = today["trade_count"]
        t_date = today["date"]
        today_section = (
            '<!-- 今日表现 -->\n'
            '<div style="background:var(--card-bg);border:1px solid var(--border);'
            'border-radius:16px;padding:24px 28px;margin-bottom:24px;">\n'
            '  <div style="font-size:14px;color:var(--text-dim);'
            'margin-bottom:16px;display:flex;align-items:center;gap:8px;">\n'
            '    <span style="font-size:18px;">&#x1F4C5;</span>\n'
            '    今日表现（' + t_date + '）\n'
            '  </div>\n'
            '  <div style="display:grid;'
            'grid-template-columns:repeat(auto-fit,minmax(160px,1fr));'
            'gap:16px;">\n'
            '    <div style="text-align:center;">\n'
            '      <div style="font-size:12px;color:var(--text-dim);'
            'margin-bottom:6px;">当日盈亏</div>\n'
            '      <div style="font-size:24px;font-weight:700;" class="' +
            t_total_cls + '">' + t_total_str + '</div>\n'
            '    </div>\n'
            '    <div style="text-align:center;">\n'
            '      <div style="font-size:12px;color:var(--text-dim);'
            'margin-bottom:6px;">当日收益率</div>\n'
            '      <div style="font-size:24px;font-weight:700;" class="' +
            t_ret_cls + '">' + t_ret_str + '</div>\n'
            '    </div>\n'
            '    <div style="text-align:center;">\n'
            '      <div style="font-size:12px;color:var(--text-dim);'
            'margin-bottom:6px;">持仓盈亏</div>\n'
            '      <div style="font-size:24px;font-weight:700;" class="' +
            t_hold_cls + '">' + t_hold_str + '</div>\n'
            '    </div>\n'
            '    <div style="text-align:center;">\n'
            '      <div style="font-size:12px;color:var(--text-dim);'
            'margin-bottom:6px;">交易盈亏</div>\n'
            '      <div style="font-size:24px;font-weight:700;" class="' +
            t_trade_cls + '">' + t_trade_str + '</div>\n'
            '    </div>\n'
            '    <div style="text-align:center;">\n'
            '      <div style="font-size:12px;color:var(--text-dim);'
            'margin-bottom:6px;">手续费</div>\n'
            '      <div style="font-size:24px;font-weight:700;'
            'color:var(--orange);">' + t_fee_str + '</div>\n'
            '    </div>\n'
            '    <div style="text-align:center;">\n'
            '      <div style="font-size:12px;color:var(--text-dim);'
            'margin-bottom:6px;">成交笔数</div>\n'
            '      <div style="font-size:24px;font-weight:700;'
            'color:var(--text);">' + str(t_count) + ' 笔</div>\n'
            '    </div>\n'
            '  </div>\n'
            '</div>\n'
        )
    else:
        today_section = ""

    # 拼接 HTML（花括号无需转义）
    html = """<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>LazyPigQuant 看板</title>
<script src="https://cdn.bootcdn.net/ajax/libs/Chart.js/4.4.1/chart.umd.min.js"></script>
<style>
:root {
    --bg: #0f1117;
    --card-bg: #1a1d27;
    --border: #2a2e3b;
    --text: #e0e0e0;
    --text-dim: #888;
    --green: #22c55e;
    --red: #ef4444;
    --blue: #3b82f6;
    --orange: #f59e0b;
}
* { margin:0; padding:0; box-sizing:border-box; }
body { font-family: -apple-system, "Microsoft YaHei", sans-serif; background: var(--bg); color: var(--text); line-height:1.6; }
.container { max-width:1400px; margin:0 auto; padding:20px; }

.header { text-align:center; padding:30px 0; border-bottom:1px solid var(--border); margin-bottom:24px; }
.header h1 { font-size:32px; font-weight:700; letter-spacing:2px; color:#fff; margin-bottom:8px; }
.header .subtitle { font-size:14px; color:var(--text-dim); }

.metrics-grid { display:grid; grid-template-columns:repeat(auto-fit,minmax(180px,1fr)); gap:16px; margin-bottom:24px; }
.metric-card { background:var(--card-bg); border:1px solid var(--border); border-radius:12px; padding:18px 20px; text-align:center; }
.metric-label { font-size:12px; color:var(--text-dim); margin-bottom:6px; text-transform:uppercase; letter-spacing:0.5px; }
.metric-value { font-size:26px; font-weight:700; }
.positive { color:var(--green); }
.negative { color:var(--red); }
.neutral { color:var(--blue); }

.nav-grid { display:grid; grid-template-columns:repeat(auto-fit,minmax(320px,1fr)); gap:20px; margin-bottom:32px; }
.nav-card { background:var(--card-bg); border:1px solid var(--border); border-radius:16px; padding:32px 28px; cursor:pointer; transition: all 0.2s; text-decoration:none; color:var(--text); display:block; }
.nav-card:hover { border-color:var(--blue); transform:translateY(-3px); box-shadow:0 8px 32px rgba(59,130,246,0.15); }
.nav-card .icon { font-size:40px; margin-bottom:12px; }
.nav-card .title { font-size:20px; font-weight:700; margin-bottom:8px; }
.nav-card .desc { font-size:13px; color:var(--text-dim); line-height:1.5; }

.btn { display:inline-block; padding:10px 20px; border-radius:8px; border:none; font-size:14px; font-weight:600; cursor:pointer; text-decoration:none; transition:0.15s; }
.btn-primary { background:var(--blue); color:white; }
.btn-primary:hover { background:#2563eb; }
.btn-green { background:var(--green); color:white; }
.btn-green:hover { background:#16a34a; }
.btn-orange { background:var(--orange); color:#000; }
.btn-orange:hover { background:#d97706; }
.btn-group { display:flex; gap:12px; flex-wrap:wrap; margin-bottom:20px; }

.footer { text-align:center; padding:24px 0; border-top:1px solid var(--border); color:#555; font-size:13px; margin-top:32px; }

@media(max-width:900px){
    .metrics-grid{grid-template-columns:repeat(2,1fr);}
    .nav-grid{grid-template-columns:1fr;}
}
</style>
</head>
<body>
<div class="container">

<div class="header">
    <h1>LazyPigQuant</h1>
</div>

<!-- 概要指标 -->
<div class="metrics-grid">
    <div class="metric-card">
        <div class="metric-label">累计盈亏</div>
        <div class="metric-value """ + cum_cls + """">""" + cum_str + """</div>
    </div>
    <div class="metric-card">
        <div class="metric-label">总收益率</div>
        <div class="metric-value """ + ret_cls + """">""" + ret_str + """</div>
    </div>
    <div class="metric-card">
        <div class="metric-label">最大回撤</div>
        <div class="metric-value negative">""" + dd_str + """</div>
    </div>
    <div class="metric-card">
        <div class="metric-label">净买卖</div>
        <div class="metric-value """ + net_cls + """">""" + net_str + """</div>
    </div>
    <div class="metric-card">
        <div class="metric-label">交易日数</div>
        <div class="metric-value neutral">""" + days_str + """</div>
    </div>
    <div class="metric-card">
        <div class="metric-label">最新日期</div>
        <div style="font-size:14px;color:var(--text-dim);padding-top:8px;">""" + latest_date + """</div>
    </div>
</div>

""" + today_section + """

<!-- 操作按钮 -->
<div class="btn-group">
    <a href="/refresh" class="btn btn-green" onclick="return confirm('确认重新计算 PnL 并刷新报告？')">刷新数据</a>
    <a href="/report" class="btn btn-primary" target="_blank">收益曲线报告</a>
    <a href="/flow" class="btn btn-orange" target="_blank">净买卖统计</a>
</div>

<!-- 导航卡片 -->
<div class="nav-grid">
    <a href="/report" class="nav-card" target="_blank">
        <div class="icon">&#x1F4C8;</div>
        <div class="title">收益曲线报告</div>
        <div class="desc">累计收益曲线、净值曲线、回撤曲线、每日盈亏柱状图、月度收益热力图</div>
    </a>
    <a href="/flow" class="nav-card" target="_blank">
        <div class="icon">&#x1F4CA;</div>
        <div class="title">今日买卖明细</div>
        <div class="desc">今日各标的买入/卖出/净买卖金额、成交笔数、柱状图</div>
    </a>
    <a href="/position" class="nav-card" target="_blank">
        <div class="icon">&#x1F4B0;</div>
        <div class="title">持仓市值透视</div>
        <div class="desc">当前持仓市值分布、持仓盈亏、日市值变化、明细表格</div>
    </a>
    <a href="/stock-pnl" class="nav-card" target="_blank">
        <div class="icon">&#x1F4CA;</div>
        <div class="title">各标的 PnL 明细</div>
        <div class="desc">每只标的持仓盈亏、交易盈亏、手续费明细表格</div>
    </a>
    <a href="/multi-strategy" class="nav-card" target="_blank">
        <div class="icon">&#x1F4C9;</div>
        <div class="title">多策略盈亏统计</div>
        <div class="desc">多策略 PnL 曲线对比、累计盈亏柱状图、汇总曲线</div>
    </a>
    <a href="/realized-pnl" class="nav-card" target="_blank">
        <div class="icon">&#x1F4B1;</div>
        <div class="title">已实现收益（LIFO）</div>
        <div class="desc">基于逐笔成交流水的后进先出法核算，按标的/日期汇总</div>
    </a>
    <a href="/unrealized-pnl" class="nav-card" target="_blank">
        <div class="icon">&#x1F4C8;</div>
        <div class="title">未实现收益</div>
        <div class="desc">基于持仓数据的浮动盈亏核算，成本 vs 市值</div>
    </a>
    <a href="/adapter" class="nav-card">
        <div class="icon">&#x2699;</div>
        <div class="title">适配器</div>
        <div class="desc">管理 SELECTIVE_START_DATE 配置，控制标的历史回溯起始日期</div>
    </a>
    <a href="/volatility" class="nav-card" target="_blank">
        <div class="icon">&#x1F4C9;</div>
        <div class="title">持仓波动率</div>
        <div class="desc">各持仓标的半年/一年/三年年化波动率，按一年波幅降序</div>
    </a>
    <a href="/cost" class="nav-card" target="_blank">
        <div class="icon">&#x1F4B0;</div>
        <div class="title">逐笔成本</div>
        <div class="desc">查看备份委托队列 CSV，逐笔成交明细</div>
    </a>
</div>

<div class="footer">
    <p>LazyPigQuant v1.0</p>
</div>

</div>

<script>
// 自动刷新已禁用：防止与手动刷新并发冲突
// 数据请通过首页「刷新数据」按钮手动触发
</script>

</body>
</html>"""
    return html


# ============================================================
# 各标的 PnL 明细页面
# ============================================================

def build_stock_pnl_html():
    """生成各标的 PnL 明细独立页面"""
    today = get_today_pnl()
    if not today:
        return None

    t_date = today["date"]
    t_date_fmt = t_date.replace("-", "")
    prev_date = get_prev_trading_day(t_date_fmt)
    per_stock = calc_daily_pnl_by_stock(t_date_fmt, prev_date)

    if not per_stock:
        return None

    # 按持仓盈亏排序（亏损在前）
    per_stock_sorted = sorted(per_stock, key=lambda x: x.get('hold_pnl', 0))

    total_hp = 0
    total_tp = 0
    total_tf = 0
    rows_html = ""
    for s in per_stock_sorted:
        sid = str(s.get('SecurityID', ''))
        name = s.get('name', '')
        hp = s.get('hold_pnl', 0)
        tp = s.get('trade_pnl', 0)
        tf = s.get('trade_fee', 0)
        total_hp += hp
        total_tp += tp
        total_tf += tf
        hp_cls = "positive" if hp >= 0 else "negative"
        tp_cls = "positive" if tp >= 0 else "negative"
        rows_html += (
            '<tr>'
            '<td style="padding:8px 10px;font-size:13px;border-bottom:1px solid var(--border);">' + sid + '</td>'
            '<td style="padding:8px 10px;font-size:13px;border-bottom:1px solid var(--border);">' + name + '</td>'
            '<td style="padding:8px 10px;font-size:13px;text-align:right;border-bottom:1px solid var(--border);" class="' + hp_cls + '">'
            + _fmt_int(hp) + '</td>'
            '<td style="padding:8px 10px;font-size:13px;text-align:right;border-bottom:1px solid var(--border);" class="' + tp_cls + '">'
            + _fmt_int(tp) + '</td>'
            '<td style="padding:8px 10px;font-size:13px;text-align:right;border-bottom:1px solid var(--border);color:var(--orange);">'
            + _fmt_int(tf) + '</td>'
            '</tr>'
        )
    # 汇总行
    sum_hp_cls = "positive" if total_hp >= 0 else "negative"
    sum_tp_cls = "positive" if total_tp >= 0 else "negative"
    rows_html += (
        '<tr style="font-weight:700;border-top:2px solid var(--blue);">'
        '<td colspan="2" style="padding:10px;font-size:13px;text-align:center;">汇总</td>'
        '<td style="padding:10px;font-size:13px;text-align:right;" class="' + sum_hp_cls + '">'
        + _fmt_int(total_hp) + '</td>'
        '<td style="padding:10px;font-size:13px;text-align:right;" class="' + sum_tp_cls + '">'
        + _fmt_int(total_tp) + '</td>'
        '<td style="padding:10px;font-size:13px;text-align:right;color:var(--orange);">'
        + _fmt_int(total_tf) + '</td>'
        '</tr>'
    )

    html = ("<!DOCTYPE html>\n"
            "<html lang='zh-CN'>\n"
            "<head>\n"
            "<meta charset='UTF-8'>\n"
            "<meta name='viewport' content='width=device-width, initial-scale=1.0'>\n"
            "<title>各标的 PnL 明细 - LazyPigQuant</title>\n"
            "<style>\n"
            ":root {\n"
            "    --bg: #0f1117;\n"
            "    --card-bg: #1a1d27;\n"
            "    --border: #2a2e3b;\n"
            "    --text: #e0e0e0;\n"
            "    --text-dim: #888;\n"
            "    --green: #22c55e;\n"
            "    --red: #ef4444;\n"
            "    --blue: #3b82f6;\n"
            "    --orange: #f59e0b;\n"
            "}\n"
            "* { margin:0; padding:0; box-sizing:border-box; }\n"
            "body { font-family: -apple-system, 'Microsoft YaHei', sans-serif; "
            "background: var(--bg); color: var(--text); line-height:1.6; }\n"
            ".container { max-width:1200px; margin:0 auto; padding:20px; }\n"
            ".header { text-align:center; padding:30px 0; "
            "border-bottom:1px solid var(--border); margin-bottom:24px; }\n"
            ".header h1 { font-size:32px; font-weight:700; "
            "letter-spacing:2px; color:#fff; margin-bottom:8px; }\n"
            ".header .subtitle { font-size:14px; color:var(--text-dim); }\n"
            ".back-link { display:inline-block; margin-bottom:20px; "
            "color:var(--blue); text-decoration:none; font-size:14px; }\n"
            ".back-link:hover { text-decoration:underline; }\n"
            ".table-card { background:var(--card-bg); border:1px solid var(--border); "
            "border-radius:16px; padding:24px 28px; margin-bottom:24px; overflow-x:auto; }\n"
            ".table-card h2 { font-size:18px; margin-bottom:16px; "
            "display:flex; align-items:center; gap:8px; }\n"
            "table { width:100%; border-collapse:collapse; }\n"
            "th { text-align:left; padding:10px; font-size:12px; "
            "color:var(--text-dim); border-bottom:2px solid var(--border); }\n"
            ".positive { color:var(--green); }\n"
            ".negative { color:var(--red); }\n"
            ".footer { text-align:center; padding:24px 0; "
            "border-top:1px solid var(--border); color:#555; font-size:13px; margin-top:32px; }\n"
            "</style>\n"
            "</head>\n"
            "<body>\n"
            "<div class='container'>\n"
            "    <div class='header'>\n"
            "        <h1>LazyPigQuant</h1>\n"
            "        <div class='subtitle'>各标的 PnL 明细（" + t_date + "）</div>\n"
            "    </div>\n"
            "    <a href='/' class='back-link'>&#x2190; 返回首页</a>\n"
            "    <div class='table-card'>\n"
            "        <h2>&#x1F4CB; 各标的 PnL 明细</h2>\n"
            "        <table>\n"
            "            <thead>\n"
            "                <tr>\n"
            "                    <th>代码</th>\n"
            "                    <th>名称</th>\n"
            "                    <th style='text-align:right;'>持仓盈亏</th>\n"
            "                    <th style='text-align:right;'>交易盈亏</th>\n"
            "                    <th style='text-align:right;'>手续费</th>\n"
            "                </tr>\n"
            "            </thead>\n"
            "            <tbody>\n" +
            rows_html +
            "            </tbody>\n"
            "        </table>\n"
            "    </div>\n"
            "    <div class='footer'>\n"
            "        <p>LazyPigQuant v1.0</p>\n"
            "    </div>\n"
            "</div>\n"
            "</body>\n"
            "</html>")
    return html


# ============================================================
# 路由
# ============================================================

@app.route("/")
def index():
    return build_index_html()


@app.route("/report")
def report():
    html = read_html("pnl")
    if html is None:
        return "<h2 style='color:#ef4444;padding:40px;'>report.html 不存在，请先点击首页「刷新数据」生成报告。</h2>", 404
    return html


@app.route("/flow")
def flow():
    html = read_html("flow")
    if html is None:
        return "<h2 style='color:#ef4444;padding:40px;'>flow_report.html 不存在，请先点击首页「刷新数据」生成报告。</h2>", 404
    return html


@app.route("/position")
def position():
    # 动态生成，每次请求都用最新 CSV 数据
    from position_view import build_position_detail, generate_position_html
    records, date_str = build_position_detail()
    if records is None:
        return "<h2 style='color:#ef4444;padding:40px;'>未找到持仓数据，请确认 C:\\fileexportqmt\\position 目录是否有文件。</h2>", 404
    html = generate_position_html(records, date_str, output_path=None)
    return html


@app.route("/stock-pnl")
def stock_pnl():
    html = build_stock_pnl_html()
    if html is None:
        return "<h2 style='color:#ef4444;padding:40px;'>暂无 PnL 数据，请先点击首页「刷新数据」。</h2>", 404
    return html


@app.route("/realized-pnl")
def realized_pnl():
    from realized_pnl import build_realized_pnl_html
    return build_realized_pnl_html()


@app.route("/volatility")
def volatility():
    from volatility_view import build_volatility_html
    return build_volatility_html()


@app.route("/cost")
def cost_list():
    from cost_view import build_cost_list_html
    return build_cost_list_html()


@app.route("/cost-detail")
def cost_detail():
    from cost_view import build_cost_detail_html
    date_str = request.args.get("date", "")
    filename = request.args.get("file", "")
    if not date_str or not filename:
        return "参数缺失", 400
    return build_cost_detail_html(date_str, filename)


@app.route("/watchlist-add")
def watchlist_add():
    from volatility_view import add_watchlist_code
    code = request.args.get("code", "").strip()
    if code:
        add_watchlist_code(code)
    return redirect("/volatility")


@app.route("/watchlist-remove")
def watchlist_remove():
    from volatility_view import remove_watchlist_code
    code = request.args.get("code", "").strip()
    if code:
        remove_watchlist_code(code)
    return redirect("/volatility")


@app.route("/unrealized-pnl")
def unrealized_pnl():
    from unrealized_pnl import build_unrealized_pnl_html
    return build_unrealized_pnl_html()



@app.route("/adapter", methods=["GET", "POST"])
def adapter():
    try:
        from adapter import build_adapter_html, load_config, save_config

        message = ""
        if request.method == "POST":
            action = request.form.get("action", "")
            sid = request.form.get("sid", "").strip()
            date = request.form.get("date", "").strip()
            config = load_config()

            if action == "add":
                if sid and sid not in config:
                    config[sid] = date if date else "20260601"
                    save_config(config)
                    message = f"已添加 {sid}，起始日期 {config[sid]}"
                elif sid in config:
                    message = f"{sid} 已存在"

            elif action == "update":
                if sid in config:
                    config[sid] = date
                    save_config(config)
                    message = f"已更新 {sid}，起始日期 {date}"

            elif action == "remove":
                if sid in config:
                    del config[sid]
                    save_config(config)
                    message = f"已删除 {sid}"

            elif action == "start_pnl":
                pnl = request.form.get("pnl", "0").strip()
                try:
                    val = float(pnl)
                    config["_start_pnl"] = val
                    save_config(config)
                    message = f"已更新起始 PnL 为 {val:+,.2f}"
                except ValueError:
                    message = "无效的数值"

        return build_adapter_html(message)
    except Exception as e:
        return f"<pre style='color:#ef4444;padding:20px;'>{e}</pre>"


@app.route("/multi-strategy")
def multi_strategy():
    from multi_strategy_view import build_multi_strategy_html
    return build_multi_strategy_html()


@app.route("/refresh")
def refresh():
    if not _refresh_lock.acquire(blocking=False):
        return ("<html><body style='background:#0f1117;color:#f59e0b;"
                "font-family:-apple-system,sans-serif;padding:40px;'>"
                "<h2>&#x23F3; 正在刷新中，请稍候...</h2>"
                "<p>上一次刷新还未完成，请 10 秒后再试。</p>"
                "<a href='/' style='color:#3b82f6;'>返回首页</a>"
                "</body></html>"), 429
    try:
        results = {}
        ok1, out1 = run_script("pnl_engine.py")
        results["pnl_engine"] = {"success": ok1, "output": out1[-500:] if out1 else ""}

        ok2, out2 = run_script("report.py")
        results["report"] = {"success": ok2, "output": out2[-500:] if out2 else ""}

        ok3, out3 = run_script("flow_stats.py")
        results["flow_stats"] = {"success": ok3, "output": out3[-500:] if out3 else ""}

        ok4, out4 = run_script("position_view.py")
        results["position_view"] = {"success": ok4, "output": out4[-500:] if out4 else ""}
    finally:
        _refresh_lock.release()

    all_ok = all([ok1, ok2, ok3, ok4])
    status_color = "#22c55e" if all_ok else "#ef4444"
    status_text = "&#x2705; 全部成功" if all_ok else "&#x26A0;&#xFE0F; 部分失败"

    html = ("<!DOCTYPE html>\n"
            "<html lang='zh-CN'>\n"
            "<head>\n"
            "<meta charset='UTF-8'>\n"
            "<title>刷新结果 - LazyPigQuant</title>\n"
            "<style>\n"
            "* { margin:0; padding:0; box-sizing:border-box; }\n"
            "body { font-family: -apple-system, 'Microsoft YaHei', sans-serif; "
            "background:#0f1117; color:#e0e0e0; line-height:1.6; }\n"
            ".container { max-width:900px; margin:0 auto; padding:40px 20px; }\n"
            "h1 { font-size:28px; margin-bottom:8px; }\n"
            ".subtitle { color:#888; margin-bottom:24px; }\n"
            ".card { background:#1a1d27; border:1px solid #2a2e3b; "
            "border-radius:12px; padding:20px; margin-bottom:16px; }\n"
            ".card h3 { font-size:16px; margin-bottom:10px; }\n"
            ".card pre { background:#0f1117; padding:12px; border-radius:8px; "
            "font-size:12px; color:#aaa; overflow-x:auto; "
            "max-height:200px; overflow-y:auto; white-space:pre-wrap; }\n"
            ".badge { display:inline-block; padding:3px 10px; border-radius:20px; "
            "font-size:12px; font-weight:600; }\n"
            ".badge-ok { background:rgba(34,197,94,0.15); color:#22c55e; }\n"
            ".badge-err { background:rgba(239,68,68,0.15); color:#ef4444; }\n"
            ".btn { display:inline-block; padding:10px 20px; border-radius:8px; "
            "background:#3b82f6; color:white; text-decoration:none; "
            "font-size:14px; font-weight:600; margin-top:16px; margin-right:12px; }\n"
            ".btn:hover { background:#2563eb; }\n"
            "</style>\n"
            "</head>\n"
            "<body>\n"
            "<div class='container'>\n"
            "<h1 style='color:" + status_color + ";'>" + status_text + "</h1>\n"
            "<div class='subtitle'>刷新时间：" +
            datetime.now().strftime("%Y-%m-%d %H:%M:%S") + "</div>\n")

    for name, info in results.items():
        badge = ("<span class='badge badge-ok'>成功</span>"
                 if info["success"]
                 else "<span class='badge badge-err'>失败</span>")
        output = info["output"] or "（无输出）"
        output = (output.replace("&", "&amp;")
                          .replace("<", "&lt;")
                          .replace(">", "&gt;"))
        html += ("<div class='card'><h3>" + name + " " + badge +
                "</h3><pre>" + output + "</pre></div>\n")

    html += ("<a href='/' class='btn'>&#x2190; 返回首页</a>\n"
             "<a href='/report' class='btn' style='background:#22c55e;'>查看收益报告 &rarr;</a>\n"
             "</div>\n</body>\n</html>")
    return html


@app.route("/api/auto-refresh")
def api_auto_refresh():
    """后台自动刷新接口：运行全部计算脚本，返回 JSON"""
    if not _refresh_lock.acquire(blocking=False):
        return jsonify({"success": False, "message": "刷新进行中，请稍后重试",
                        "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S")})
    try:
        results = {}
        ok1, out1 = run_script("pnl_engine.py")
        results["pnl_engine"] = {"success": ok1, "output": out1[-300:] if out1 else ""}

        ok2, out2 = run_script("report.py")
        results["report"] = {"success": ok2, "output": out2[-300:] if out2 else ""}

        ok3, out3 = run_script("flow_stats.py")
        results["flow_stats"] = {"success": ok3, "output": out3[-300:] if out3 else ""}

        ok4, out4 = run_script("position_view.py")
        results["position_view"] = {"success": ok4, "output": out4[-300:] if out4 else ""}
    finally:
        _refresh_lock.release()

    all_ok = all([ok1, ok2, ok3, ok4])
    return jsonify({
        "success": all_ok,
        "message": "全部成功" if all_ok else "部分失败",
        "results": results,
        "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    })


@app.route("/api/summary")
def api_summary():
    return jsonify({
        "pnl": get_pnl_summary(),
        "flow": get_flow_summary(),
        "update_time": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    })


# ============================================================
# 启动
# ============================================================

if __name__ == "__main__":
    for f in ["report.html", "flow_report.html", "position_report.html"]:
        fp = os.path.join(BASE_DIR, f)
        if not os.path.exists(fp):
            print("[警告] " + f + " 不存在，请先运行对应脚本生成。")

    print("=" * 60)
    print("LazyPigQuant Web 看板启动中...")
    print("内网访问：http://127.0.0.1:9000")
    print("外网访问：http://43.142.141.249:9000")
    print("=" * 60)

    app.run(host="0.0.0.0", port=9000, debug=False)
