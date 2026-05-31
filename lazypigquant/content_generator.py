"""
小红书发布内容生成器
读取 PnL、资金流向、持仓数据，生成三部分结构化文案：
  第一部分：今日交易概况（盈亏、百分比、净买卖、盈利/亏损前三）
  第二部分：累计绩效指标（累计盈亏、年化收益、夏普、最大回撤、交易天数等）
  第三部分：持仓市值分析（前三重仓深度分析、重仓逻辑、集中度风险）
"""

import os
import sys
import numpy as np
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import pandas as pd
from position_view import build_position_detail
from pnl_engine import (
    calc_daily_pnl,
    calc_daily_pnl_by_stock,
    get_prev_trading_day,
    shorten_name,
)
from flow_stats import build_today_flow_detail

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
PNL_CSV = os.path.join(BASE_DIR, "pnl_series.csv")
INITIAL_CAPITAL = 500_000


def _fmt_money(v):
    """格式化金额：带正负号和千分位"""
    if v is None:
        return "0"
    v = float(v)
    sign = "+" if v >= 0 else ""
    return f"{sign}{v:,.0f}"


def _fmt_pct(v):
    """格式化百分比"""
    if v is None:
        return "0.00%"
    v = float(v)
    sign = "+" if v >= 0 else ""
    return f"{sign}{v:.2f}%"


def _get_latest_date():
    """从 pnl_series.csv 获取最新交易日"""
    if not os.path.exists(PNL_CSV):
        return None
    df = pd.read_csv(PNL_CSV)
    if df.empty:
        return None
    return str(df['date'].iloc[-1])


def _load_pnl_df():
    """加载 PnL 序列 DataFrame"""
    if not os.path.exists(PNL_CSV):
        return None
    return pd.read_csv(PNL_CSV)


# ============================================================
# 第一部分：今日交易概况
# ============================================================

def build_part1_today():
    """生成今日交易概况"""
    now = datetime.now()
    today_str = now.strftime("%Y%m%d")
    prev_day = get_prev_trading_day(today_str)

    if prev_day is None:
        return "（暂无今日数据）"

    # 今日总 PnL
    daily = calc_daily_pnl(today_str, prev_day)
    if daily is None:
        return "（暂无今日数据）"

    # 各标的 PnL
    per_stock = calc_daily_pnl_by_stock(today_str, prev_day)

    # 资金流向
    flow_records, flow_date = build_today_flow_detail()

    # 日期格式化
    date_fmt = f"{today_str[:4]}-{today_str[4:6]}-{today_str[6:8]}"

    lines = []
    lines.append("PART 1 · 今日交易概况")
    lines.append(f"交易日：{date_fmt}")
    lines.append("")

    # 核心指标
    total_pnl = daily['total_pnl']
    hold_pnl = daily['hold_pnl']
    trade_pnl = daily['trade_pnl']
    trade_fee = daily['trade_fee']
    trade_count = daily['trade_count']

    # 用初始资金算日收益率
    daily_return = total_pnl / INITIAL_CAPITAL * 100

    lines.append(f"今日盈亏：{_fmt_money(total_pnl)}（{_fmt_pct(daily_return)}）")
    lines.append(f"持仓盈亏：{_fmt_money(hold_pnl)}")
    lines.append(f"交易盈亏：{_fmt_money(trade_pnl)}")
    lines.append(f"手续费：{_fmt_money(trade_fee)}")
    lines.append(f"成交笔数：{trade_count} 笔")
    lines.append("")

    # 净买卖
    if flow_records:
        total_buy = sum(r['buy_amount'] for r in flow_records)
        total_sell = sum(r['sell_amount'] for r in flow_records)
        net_flow = total_buy - total_sell
        lines.append(f"今日净买卖：{_fmt_money(net_flow)}")
        lines.append(f"  买入 {_fmt_money(total_buy)} / 卖出 {_fmt_money(total_sell)}")
        lines.append("")

    # 盈利/亏损前三
    if per_stock:
        # 按总 PnL（hold + trade）排序
        for s in per_stock:
            s['total'] = s['hold_pnl'] + s['trade_pnl'] + s['trade_fee']

        sorted_pnl = sorted(per_stock, key=lambda x: x['total'], reverse=True)

        # 盈利前三
        gainers = [s for s in sorted_pnl if s['total'] > 0][:3]
        if gainers:
            lines.append("盈利前三：")
            for g in gainers:
                lines.append(f"  {g['name']}({g['SecurityID']}) {_fmt_money(g['total'])}")
            lines.append("")

        # 亏损前三
        losers = [s for s in sorted_pnl if s['total'] < 0]
        losers.sort(key=lambda x: x['total'])
        losers = losers[:3]
        if losers:
            lines.append("亏损前三：")
            for l in losers:
                lines.append(f"  {l['name']}({l['SecurityID']}) {_fmt_money(l['total'])}")
            lines.append("")

    return "\n".join(lines)


# ============================================================
# 第二部分：累计绩效指标
# ============================================================

def build_part2_metrics():
    """生成累计绩效指标"""
    df = _load_pnl_df()
    if df is None or df.empty:
        return "（暂无累计数据）"

    # 累计盈亏
    cum_pnl = float(df['cum_pnl'].iloc[-1])

    # 总收益率
    total_return = float(df['return_pct'].iloc[-1])

    # 最大回撤
    max_dd = float(df['drawdown'].min())

    # 交易天数
    n_days = len(df)

    # 日期范围
    start_date = str(df['date'].iloc[0])
    end_date = str(df['date'].iloc[-1])

    # 日收益率序列
    daily_returns = df['daily_return'].values / 100.0  # 转为小数

    # 年化收益率（年化系数取252个交易日）
    if n_days > 0:
        annualized_return = (1 + total_return / 100) ** (252 / n_days) - 1
    else:
        annualized_return = 0

    # 夏普比率（假设无风险利率为0，简化为年化）
    mean_daily = np.mean(daily_returns)
    std_daily = np.std(daily_returns, ddof=1)
    if std_daily > 0:
        sharpe = (mean_daily / std_daily) * np.sqrt(252)
    else:
        sharpe = 0

    # 胜率
    win_days = int(np.sum(daily_returns > 0))
    win_rate = win_days / n_days * 100 if n_days > 0 else 0

    # 盈亏比
    pos_returns = daily_returns[daily_returns > 0]
    neg_returns = daily_returns[daily_returns < 0]
    avg_win = np.mean(pos_returns) if len(pos_returns) > 0 else 0
    avg_loss = abs(np.mean(neg_returns)) if len(neg_returns) > 0 else 1e-9
    profit_factor = (avg_win * win_days) / (avg_loss * (n_days - win_days)) if (n_days - win_days) > 0 else 999

    # 卡玛比率
    calmar = annualized_return / abs(max_dd / 100) if max_dd != 0 else 0

    # 年化波动率
    annual_vol = std_daily * np.sqrt(252) * 100

    lines = []
    lines.append("PART 2 · 累计绩效指标")
    lines.append(f"统计区间：{start_date} ~ {end_date}（{n_days} 个交易日）")
    lines.append("")

    lines.append(f"累计盈亏：{_fmt_money(cum_pnl)}")
    lines.append(f"总收益率：{_fmt_pct(total_return)}")
    lines.append(f"年化收益率：{_fmt_pct(annualized_return * 100)}")
    lines.append(f"夏普比率：{sharpe:.2f}")
    lines.append(f"最大回撤：{_fmt_pct(max_dd)}")
    lines.append(f"年化波动率：{annual_vol:.2f}%")
    lines.append(f"卡玛比率：{calmar:.2f}")
    lines.append(f"胜率：{win_rate:.1f}%（{win_days}/{n_days}）")
    lines.append(f"盈亏比：{profit_factor:.2f}")

    return "\n".join(lines)


# ============================================================
# 第三部分：持仓市值分析
# ============================================================

# ETF 分析资料库：代码 -> (类别, 跟踪指数, 成分说明, 重仓逻辑)
ETF_INFO = {
    513180: {
        'category': '港股科技',
        'tracking': '恒生科技指数',
        'desc': '腾讯、阿里、美团、小米、京东等30只港股科技龙头',
        'reasons': [
            '恒生科技经历2021-2024深度回调后估值处于历史低位，均值回归潜力大',
            'AI大模型浪潮下港股科技巨头是核心受益标的，业绩弹性强',
            '港股通南下资金持续流入，科技板块是重点配置方向',
            '美联储降息周期利好成长股估值修复，科技股beta弹性大',
        ],
        'risks': '港股流动性偏低、中美监管风险、平台经济政策不确定性',
    },
    518880: {
        'category': '黄金/避险',
        'tracking': '上海金交所Au99.99现货黄金',
        'desc': '实物黄金合约，紧跟国际金价走势',
        'reasons': [
            '全球央行持续增持黄金储备，去美元化趋势增强黄金配置价值',
            '美联储降息周期开启，实际利率下行是黄金上涨的核心驱动力',
            '黄金与权益资产相关性低（~0.1），是组合中有效的风险对冲工具',
            '地缘政治风险（俄乌、中东）持续发酵，避险需求支撑金价',
        ],
        'risks': '金价短期波动受美元指数和美联储政策摇摆影响，单边行情不可持续',
    },
    513630: {
        'category': '港股红利',
        'tracking': '恒生港股通高股息低波动指数',
        'desc': '港股通内高股息、低波动蓝筹股',
        'reasons': [
            '港股高股息标的股息率普遍5%-8%，远超A股红利和银行理财收益',
            '低波动策略在市场震荡期抗跌性强，具备天然防御属性',
            '港股红利税改革预期（H股红利税或从20%下调），潜在政策红利',
            '全球利率下行周期，高股息资产的相对吸引力持续抬升',
        ],
        'risks': '港股市场整体下行时红利股也难独善其身，需关注汇率波动',
    },
    501018: {
        'category': '原油/商品',
        'tracking': '国际原油价格（LOF）',
        'desc': '跟踪国际原油期货价格走势',
        'reasons': [
            'OPEC+持续减产托底油价，供给端对油价形成支撑',
            '全球经济复苏预期推动能源需求增长',
        ],
        'risks': '原油价格受地缘政治和OPEC+政策波动大，LOF有溢价风险',
    },
    510500: {'category': 'A股宽基', 'tracking': '中证500指数', 'desc': '中盘成长股代表', 'reasons': ['A股中盘估值合理，具备成长弹性'], 'risks': 'A股系统性风险'},
    512100: {'category': 'A股宽基', 'tracking': '中证1000指数', 'desc': '小盘成长股代表', 'reasons': ['小盘股弹性大，适合网格策略'], 'risks': '小盘股波动剧烈，回撤风险高'},
    513080: {'category': '欧洲市场', 'tracking': '法国CAC40指数', 'desc': '法国40只蓝筹股', 'reasons': ['欧洲降息领先全球，欧股估值相对美股有折价'], 'risks': '欧洲经济复苏乏力，政治不确定性'},
    513280: {'category': '港股行业', 'tracking': '恒生生物科技指数', 'desc': '港股生物科技龙头', 'reasons': ['创新药出海逻辑，港股医药估值处于历史底部'], 'risks': '创新药研发失败风险，FDA审批不确定性'},
    513290: {'category': '美股行业', 'tracking': '纳斯达克生物科技指数', 'desc': '美股生物科技龙头', 'reasons': ['美股创新药是全球医药创新核心，AI制药催化'], 'risks': '高利率对biotech估值压制'},
    513310: {'category': '亚太科技', 'tracking': '中韩半导体指数', 'desc': '中韩半导体龙头', 'reasons': ['AI芯片周期驱动半导体需求，中韩产业链互补'], 'risks': '半导体周期性强，地缘政治风险'},
    513400: {'category': '美股宽基', 'tracking': '道琼斯工业指数', 'desc': '美国蓝筹工业股', 'reasons': ['美国经济韧性超预期，道指价值风格防御性强'], 'risks': '美股估值偏高，回调风险'},
    513500: {'category': '美股宽基', 'tracking': '标普500指数', 'desc': '美国大盘股代表', 'reasons': ['全球最优质资产，AI驱动科技巨头盈利增长'], 'risks': '美股集中度过高（七巨头），估值回调风险'},
    513520: {'category': '亚太市场', 'tracking': '日经225指数', 'desc': '日本蓝筹股', 'reasons': ['日本走出通缩，企业治理改革，巴菲特加仓日本'], 'risks': '日元汇率波动，日本央行加息风险'},
    520870: {'category': '新兴市场', 'tracking': '巴西IBOVESPA指数', 'desc': '巴西大盘股', 'reasons': ['大宗商品超级周期利好巴西资源股'], 'risks': '巴西政治不稳定，货币雷亚尔波动大'},
    159329: {'category': '新兴市场', 'tracking': '沙特指数', 'desc': '沙特大盘股', 'reasons': ['沙特Vision2030改革，中东资本活跃'], 'risks': '石油价格依赖度高，地缘风险'},
    159509: {'category': '美股行业', 'tracking': '纳斯达克科技指数', 'desc': '美股顶级科技股', 'reasons': ['AI革命核心受益标的，纳指科技龙头盈利强劲'], 'risks': '科技股估值泡沫，反垄断监管'},
    159561: {'category': '欧洲市场', 'tracking': '德国DAX指数', 'desc': '德国40只蓝筹股', 'reasons': ['德国工业基础雄厚，欧洲经济复苏受益'], 'risks': '德国制造业出口依赖度高'},
    159985: {'category': '商品/农产品', 'tracking': '大商所豆粕期货', 'desc': '豆粕期货价格', 'reasons': ['全球粮食安全关注度提升，豆粕需求刚性'], 'risks': '农产品价格受天气和政策影响大'},
    164824: {'category': '新兴市场', 'tracking': '印度Nifty50指数（LOF）', 'desc': '印度蓝筹股', 'reasons': ['印度人口红利+制造业转移，GDP增速全球领先'], 'risks': '卢比贬值，外资流出风险，LOF溢价'},
    159915: {'category': 'A股宽基', 'tracking': '创业板指数', 'desc': '创业板龙头', 'reasons': ['创业板代表中国新经济，估值回调后配置价值显现'], 'risks': '创业板波动大，成长股杀估值风险'},
    515100: {'category': 'A股策略', 'tracking': '红利低波100指数', 'desc': 'A股高股息低波动', 'reasons': ['A股红利风格近年超额收益显著，低波策略防御性强'], 'risks': '红利风格拥挤后可能均值回归'},
    588000: {'category': 'A股宽基', 'tracking': '科创50指数', 'desc': '科创板龙头', 'reasons': ['科技创新国家战略，半导体+AI核心赛道'], 'risks': '科创板高估值，盈利不确定性大'},
    513730: {'category': '新兴市场', 'tracking': '东南亚科技指数', 'desc': '东南亚科技龙头', 'reasons': ['东南亚数字经济高速增长，产业链转移受益'], 'risks': '新兴市场波动大，汇率风险'},
}


def build_part3_position_analysis():
    """生成持仓市值分析，重点分析前三重仓及重仓逻辑"""
    records, date_str = build_position_detail()

    if records is None:
        return "（暂无持仓数据）"

    from datetime import datetime as dt
    NOW = dt.now()

    top3 = records[:3]
    total_mv = sum(r['market_value'] for r in records)
    pnl_total = sum(r['hold_pnl'] for r in records)
    top3_mv = sum(r['market_value'] for r in top3)
    top3_ratio = top3_mv / total_mv * 100 if total_mv > 0 else 0

    lines = []
    lines.append("PART 3 · 持仓市值分析")
    lines.append("")

    # 总体概览
    lines.append(f"当前持仓 {len(records)} 只标的，总市值 {_fmt_money(total_mv)}。")
    lines.append(f"前三重仓合计占比 {top3_ratio:.1f}%，集中度较高，值得深度剖解。")
    if pnl_total >= 0:
        lines.append(f"整体持仓盈利 {_fmt_money(pnl_total)}，策略运行健康。")
    else:
        lines.append(f"整体持仓亏损 {_fmt_money(pnl_total)}，需关注回撤控制与仓位管理。")
    lines.append("")

    # 逐一分析前三重仓
    for i, r in enumerate(top3, 1):
        sid = r['SecurityID']
        name = r['name']
        mv = r['market_value']
        cost = r['cost']
        pnl = r['hold_pnl']
        pnl_pct = pnl / cost * 100 if cost > 0 else 0
        mv_ratio = mv / total_mv * 100 if total_mv > 0 else 0
        price = r['price']
        volume = r['volume']
        avg_cost = cost / volume if volume > 0 else 0

        info = ETF_INFO.get(sid)

        lines.append(f"重仓 #{i}：{name}（{sid}）")
        lines.append(f"持仓 {_fmt_money(mv)} / 占比 {mv_ratio:.1f}% / 成本 {_fmt_money(cost)}")
        lines.append(f"盈亏 {_fmt_money(pnl)}（{_fmt_pct(pnl_pct)}）/"
                     f"均价 {avg_cost:.3f} / 现价 {price:.3f} / 持有 {volume:,} 份")
        lines.append("")

        if info:
            # 标的定位
            lines.append(f"标的定位：{info['category']}，跟踪 {info['tracking']}（{info['desc']}）")
            lines.append("")

            # 重仓逻辑
            lines.append("重仓逻辑分析：")
            for j, reason in enumerate(info['reasons'], 1):
                lines.append(f"{j}. {reason}")
            lines.append("")

            # 风险提示
            lines.append(f"潜在风险：{info['risks']}")
            lines.append("")

            # 当前状态点评
            if pnl_pct > 10:
                lines.append(f"状态点评：大幅盈利 {_fmt_pct(pnl_pct)}，收益可观。")
                lines.append(f"建议适当止盈锁定利润，同时保留底仓享受趋势延续。")
            elif pnl_pct > 3:
                lines.append(f"状态点评：稳健盈利 {_fmt_pct(pnl_pct)}，趋势良好。")
                lines.append(f"可维持当前仓位，关注趋势延续性和止盈信号。")
            elif pnl_pct > -3:
                lines.append(f"状态点评：接近成本线（{_fmt_pct(pnl_pct)}），处于合理波动区间。")
                lines.append(f"可继续按网格策略运行，耐心等待趋势明朗。")
            elif pnl_pct > -10:
                lines.append(f"状态点评：中等浮亏 {_fmt_pct(pnl_pct)}，仍在可控范围。")
                lines.append(f"需审视加仓节奏，避免在下跌趋势中过度补仓。")
            else:
                lines.append(f"状态点评：深度浮亏 {_fmt_pct(pnl_pct)}，回撤较大。")
                lines.append(f"是否触发止损线？建议重新评估该标的配置逻辑是否依然成立。")
        else:
            lines.append(f"该标的暂无详细分析模板，建议关注持仓盈亏变化和趋势方向。")

        lines.append("")

    # 集中度风险 + 板块分布
    lines.append("---")
    lines.append("集中度与板块分析：")
    lines.append("")

    if top3_ratio > 35:
        lines.append(f"前三重仓占比 {top3_ratio:.1f}%，集中度偏高。若其中任一标的出现大幅回撤，")
        lines.append(f"将对组合产生显著影响。建议考虑适度分散到相关性较低的标的。")
    elif top3_ratio > 20:
        lines.append(f"前三重仓占比 {top3_ratio:.1f}%，集中度适中，在当前多标的策略框架下合理。")
    else:
        lines.append(f"前三重仓占比 {top3_ratio:.1f}%，持仓分散度良好。")

    # 板块分布
    categories = {}
    for r in records:
        info = ETF_INFO.get(r['SecurityID'], {})
        cat = info.get('category', '其他')
        categories[cat] = categories.get(cat, 0) + r['market_value']

    lines.append("")
    lines.append("板块市值分布：")
    for cat, mv_sum in sorted(categories.items(), key=lambda x: x[1], reverse=True):
        cat_ratio = mv_sum / total_mv * 100
        bar = "█" * max(1, int(cat_ratio / 2))
        lines.append(f"  {bar} {cat}: {_fmt_money(mv_sum)}（{cat_ratio:.1f}%）")

    return "\n".join(lines)


# ============================================================
# 汇总生成
# ============================================================

def build_full_content():
    """生成完整的小红书发布文案"""
    now = datetime.now()
    parts = []

    # 标题行
    parts.append(f"量化复盘 · {now.strftime('%Y年%m月%d日')}")
    parts.append("")

    # 第一部分
    parts.append(build_part1_today())
    parts.append("")

    # 第二部分
    parts.append(build_part2_metrics())
    parts.append("")

    # 第三部分
    parts.append(build_part3_position_analysis())

    return "\n".join(parts)


def build_short_content():
    """生成精简版文案（≤950字），适配小红书 1000 字正文限制"""
    now = datetime.now()
    today_str = now.strftime("%Y%m%d")
    prev_day = get_prev_trading_day(today_str)

    lines = []
    lines.append(f"量化复盘 {now.strftime('%m/%d')}")
    lines.append("")

    # --- 今日概况（精简） ---
    if prev_day:
        daily = calc_daily_pnl(today_str, prev_day)
        flow_records, _ = build_today_flow_detail()

        if daily:
            total_pnl = daily['total_pnl']
            hold_pnl = daily['hold_pnl']
            trade_pnl = daily['trade_pnl']
            trade_count = daily['trade_count']
            daily_return = total_pnl / INITIAL_CAPITAL * 100

            lines.append(f"今日 {_fmt_money(total_pnl)}（{_fmt_pct(daily_return)}），"
                         f"持仓{_fmt_money(hold_pnl)} / 交易{_fmt_money(trade_pnl)}，{trade_count}笔成交")
            if flow_records:
                total_buy = sum(r['buy_amount'] for r in flow_records)
                total_sell = sum(r['sell_amount'] for r in flow_records)
                net = total_buy - total_sell
                lines.append(f"净买卖 {_fmt_money(net)}（买{_fmt_money(total_buy)} / 卖{_fmt_money(total_sell)}）")

    # --- 累计绩效（精简） ---
    df = _load_pnl_df()
    if df is not None and not df.empty:
        cum_pnl = float(df['cum_pnl'].iloc[-1])
        total_return = float(df['return_pct'].iloc[-1])
        n_days = len(df)
        max_dd = float(df['drawdown'].min())
        daily_returns = df['daily_return'].values / 100.0
        mean_d = np.mean(daily_returns)
        std_d = np.std(daily_returns, ddof=1)
        sharpe = (mean_d / std_d) * np.sqrt(252) if std_d > 0 else 0
        if n_days > 0:
            annualized_return = ((1 + total_return / 100) ** (252 / n_days) - 1) * 100
        else:
            annualized_return = 0
        win_days = int(np.sum(daily_returns > 0))
        win_rate = win_days / n_days * 100

        lines.append("")
        lines.append(f"累计 {_fmt_money(cum_pnl)} | 总收益{_fmt_pct(total_return)} "
                     f"| 年化{annualized_return:.1f}% | 夏普{sharpe:.2f} "
                     f"| 最大回撤{_fmt_pct(max_dd)} | 胜率{win_rate:.0f}%")

    # --- 盈利亏损前三（精简） ---
    if prev_day:
        per_stock = calc_daily_pnl_by_stock(today_str, prev_day)
        if per_stock:
            for s in per_stock:
                s['total'] = s['hold_pnl'] + s['trade_pnl'] + s['trade_fee']
            sorted_pnl = sorted(per_stock, key=lambda x: x['total'], reverse=True)
            gainers = [s for s in sorted_pnl if s['total'] > 0][:3]
            losers = [s for s in sorted_pnl if s['total'] < 0]
            losers.sort(key=lambda x: x['total'])
            losers = losers[:3]
            lines.append("")
            if gainers:
                g_str = "、".join(f"{g['name']}{_fmt_money(g['total'])}" for g in gainers)
                lines.append(f"今日TOP3盈利: {g_str}")
            if losers:
                l_str = "、".join(f"{l['name']}{_fmt_money(l['total'])}" for l in losers)
                lines.append(f"今日TOP3亏损: {l_str}")

    # --- 持仓市值分析（精简） ---
    records, _ = build_position_detail()
    if records:
        total_mv = sum(r['market_value'] for r in records)
        top3 = records[:3]
        lines.append("")
        lines.append(f"持仓23只，总市值{_fmt_money(total_mv)}，前三重仓：")
        for i, r in enumerate(top3, 1):
            sid = r['SecurityID']
            name = r['name']
            mv = r['market_value']
            pnl = r['hold_pnl']
            pnl_pct = pnl / r['cost'] * 100 if r['cost'] > 0 else 0
            ratio = mv / total_mv * 100
            info = ETF_INFO.get(sid, {})
            cat = info.get('category', '')
            reasons = info.get('reasons', [])
            # 取第一条重仓理由作为一句话概括
            reason_brief = reasons[0].split('，')[0] if reasons else ''
            lines.append(f"{i}.{name}({sid}) 占比{ratio:.0f}% {_fmt_money(pnl)}({_fmt_pct(pnl_pct)})"
                         f" | {cat} | {reason_brief}")

    return "\n".join(lines)


if __name__ == "__main__":
    print(build_full_content())
    print("\n\n===== 精简版 =====")
    print(build_short_content())
