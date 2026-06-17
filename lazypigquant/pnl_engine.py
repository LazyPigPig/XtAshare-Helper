"""
lazypigquant - PnL 计算引擎
基于 dailypnl.pyw 算法，自动遍历 position/trades 目录，
计算每日持仓盈亏、交易盈亏、手续费、总盈亏，生成累计收益序列。

数据源：C:\fileexportqmt\position\, C:\fileexportqmt\trades\
输出：pnl_series.csv（完整 PnL 序列）+ 累计收益曲线数据
"""

import os
import glob
import json
import re
from datetime import datetime

import pandas as pd
import numpy as np


# ============================================================
# 配置
# ============================================================
DATA_ROOT = r"C:\fileexportqmt"
POSITION_DIR = os.path.join(DATA_ROOT, "position")
TRADES_DIR = os.path.join(DATA_ROOT, "trades")
PNL_CSV = os.path.join(DATA_ROOT, "pnl", "pnl_grid.csv")

# 选择性回溯：与 realized_pnl.py 共享配置
SELECTIVE_CONFIG_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "selective_config.json")

def get_selective_start_date():
    """读取选择性回溯配置"""
    try:
        with open(SELECTIVE_CONFIG_PATH, "r", encoding="utf-8") as f:
            raw = json.load(f)
        return {int(k): v for k, v in raw.items() if k != "_start_pnl"}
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
                import pandas as pd
                df = pd.read_csv(fpath)
                codes.update(int(sid) for sid in df['SecurityID'].unique() if sid > 0)
            except Exception:
                pass

    # 2. 合并 SELECTIVE_START_DATE 中的品种
    for sid in get_selective_start_date():
        codes.add(sid)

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


# ============================================================
# 数据加载
# ============================================================
def list_position_files():
    """列出所有 position CSV 文件，按文件名排序"""
    files = glob.glob(os.path.join(POSITION_DIR, "*.csv"))
    files.sort(key=lambda x: os.path.basename(x))
    return files


def list_trades_files():
    """列出所有 trades CSV 文件，按文件名排序"""
    files = glob.glob(os.path.join(TRADES_DIR, "*.csv"))
    files.sort(key=lambda x: os.path.basename(x))
    return files


def extract_date_from_filename(filepath):
    """从文件名提取日期字符串 YYYYMMDD"""
    basename = os.path.basename(filepath)
    match = re.match(r'(\d{8})_', basename)
    if match:
        return match.group(1)
    return None


def load_position(date_str):
    """加载指定日期的持仓数据，只保留 universe 内标的"""
    filename = f"{date_str}_position.csv"
    filepath = os.path.join(POSITION_DIR, filename)
    if not os.path.exists(filepath):
        return None
    df = pd.read_csv(filepath)
    # 兼容不同版本的 position CSV（列顺序可能不同）
    if 'MarketPrice' not in df.columns and 'MarketValue' in df.columns and 'VolumeTotal' in df.columns:
        # 用 MarketValue / VolumeTotal 反推 MarketPrice
        df['MarketPrice'] = df['MarketValue'].astype(float) / df['VolumeTotal'].astype(float).replace(0, np.nan)
    df = df[df['SecurityID'].isin(get_dynamic_universe())]
    # 选择性回溯：对指定标的，忽略 start_date 之前的持仓贡献
    _selective_pnl = get_selective_start_date()
    for sid, start_date in _selective_pnl.items():
        if sid in get_dynamic_universe() and date_str < start_date:
            df = df[df['SecurityID'] != sid]
    df['SecurityID'] = df['SecurityID'].astype(int)
    return df


def load_trades(date_str):
    """加载指定日期的交易数据，只保留 universe 内标的"""
    filename = f"{date_str}_trades.csv"
    filepath = os.path.join(TRADES_DIR, filename)
    if not os.path.exists(filepath):
        return None
    # 检查空文件
    if os.path.getsize(filepath) < 5:
        return None
    df = pd.read_csv(filepath)
    df = df[df['SecurityID'].isin(get_dynamic_universe())]
    # 选择性回溯：对指定标的，忽略 start_date 之前的交易
    _selective_pnl = get_selective_start_date()
    for sid, start_date in _selective_pnl.items():
        if sid in get_dynamic_universe() and date_str < start_date:
            df = df[df['SecurityID'] != sid]
    # 处理空文件或无匹配行的情况
    if df.empty:
        return None
    df['SecurityID'] = df['SecurityID'].astype(int)
    return df


# ============================================================
# PnL 计算（复刻 dailypnl.pyw 算法）
# ============================================================
def calc_daily_pnl(today_str, last_str=None):
    """
    计算 single day 的 PnL
    返回 dict: hold_pnl, trade_pnl, trade_fee, total_pnl
    """
    today_pos = load_position(today_str)
    today_trades = load_trades(today_str)

    # 必须有今日持仓才能算 hold_pnl
    if today_pos is None or today_pos.empty:
        return None

    # ---- 持仓盈亏 ----
    hold_pnl_val = 0.0
    if last_str:
        last_pos = load_position(last_str)
        if last_pos is not None and not last_pos.empty:
            merged = pd.merge(last_pos, today_pos, on=['SecurityID'], how='inner')
            if not merged.empty and 'MarketPrice_y' in merged.columns:
                merged['HoldPNL'] = merged['VolumeTotal_x'].astype(float) * (
                    merged['MarketPrice_y'].astype(float) -
                    merged['MarketPrice_x'].astype(float)
                )
                hold_pnl_val = float(merged['HoldPNL'].sum())

    # ---- 交易盈亏 + 手续费 ----
    trade_pnl_val = 0.0
    trade_notional_sum = 0.0
    trade_count = 0

    if today_trades is not None and not today_trades.empty and not today_pos.empty:
        trade_merged = pd.merge(today_trades, today_pos, on=['SecurityID'], how='left')
        if (not trade_merged.empty and
                'MarketPrice' in trade_merged.columns and
                'TradePrice' in trade_merged.columns):
            # Direction=49 是卖出，TradeVolume 取负
            trade_merged['TradeVolume_adj'] = trade_merged.apply(
                lambda row: -row['TradeVolume'] if row['Direction'] == 49 else row['TradeVolume'],
                axis=1,
            )
            trade_merged['TradePNL'] = (
                trade_merged['TradeVolume_adj'].astype(float) *
                (trade_merged['MarketPrice'].astype(float) - trade_merged['TradePrice'].astype(float))
            )
            trade_pnl_val = float(trade_merged['TradePNL'].sum())
            trade_count = int(trade_merged['TradePNL'].count())  # 有成交记录的笔数

            if 'TradeNotional' in trade_merged.columns:
                trade_notional_sum = float(trade_merged['TradeNotional'].sum())

    # ---- 费用计算（与 dailypnl.pyw 一致）----
    internet_fee = -0.1 * trade_count          # 每笔交易扣 0.1 元网费
    trade_fee_rate = -0.000045 * trade_notional_sum  # 万4.5 佣金
    total_fee = internet_fee + trade_fee_rate
    total_pnl = hold_pnl_val + trade_pnl_val + total_fee

    return {
        'hold_pnl': round(hold_pnl_val, 2),
        'trade_pnl': round(trade_pnl_val, 2),
        'trade_fee': round(total_fee, 4),
        'total_pnl': round(total_pnl, 2),
        'trade_count': trade_count,
    }


def get_prev_trading_day(date_str):
    """
    从可用持仓文件中找到相对于 date_str 的前一个交易日。
    date_str 格式：YYYYMMDD，例如 "20260528"
    返回相同格式的字符串，找不到返回 None。
    """
    files = [f for f in os.listdir(POSITION_DIR) if f.endswith('_position.csv')]
    dates = sorted([f.replace('_position.csv', '') for f in files])
    prev = None
    for d in dates:
        if d < date_str:
            prev = d
        else:
            break
    return prev


def calc_daily_pnl_by_stock(today_str, last_str=None):
    """
    按标的拆分计算当日 PnL，返回 list of dicts:
    SecurityID, name, hold_pnl, trade_pnl, trade_fee
    """
    today_pos = load_position(today_str)
    today_trades = load_trades(today_str)
    if today_pos is None or today_pos.empty:
        return []

    results = []

    for sid in today_pos['SecurityID'].unique():
        sid = int(sid)
        row = today_pos[today_pos['SecurityID'] == sid].iloc[0]
        name = shorten_name(str(row.get('SecurityName', sid)))

        # ---- hold_pnl（需要 last_str）----
        hold_pnl_val = 0.0
        if last_str:
            last_pos = load_position(last_str)
            if last_pos is not None and not last_pos.empty:
                last_row = last_pos[last_pos['SecurityID'] == sid]
                if not last_row.empty and 'VolumeTotal' in last_row.columns and 'MarketPrice' in last_row.columns and 'MarketPrice' in row.index:
                    vol = float(last_row.iloc[0]['VolumeTotal'])
                    price_today = float(row['MarketPrice'])
                    price_yest = float(last_row.iloc[0]['MarketPrice'])
                    hold_pnl_val = vol * (price_today - price_yest)

        # ---- trade_pnl + trade_fee（按标的）----
        trade_pnl_val = 0.0
        trade_notional = 0.0
        trade_count = 0

        if today_trades is not None and not today_trades.empty:
            sub = today_trades[today_trades['SecurityID'] == sid]
            if not sub.empty and 'MarketPrice' in today_pos.columns:
                # 合并当日持仓价
                sub = sub.merge(today_pos[['SecurityID', 'MarketPrice']], on='SecurityID', how='left')
                if 'MarketPrice' in sub.columns and 'TradePrice' in sub.columns:
                    sub['TradeVolume_adj'] = sub.apply(
                        lambda r: -r['TradeVolume'] if r['Direction'] == 49 else r['TradeVolume'],
                        axis=1
                    )
                    sub['TradePNL'] = (
                        sub['TradeVolume_adj'].astype(float) *
                        (sub['MarketPrice'].astype(float) - sub['TradePrice'].astype(float))
                    )
                    trade_pnl_val = float(sub['TradePNL'].sum())
                    trade_count = int(sub['TradePNL'].count())
                    if 'TradeNotional' in sub.columns:
                        trade_notional = float(sub['TradeNotional'].sum())

        # ---- 该标的分摊手续费（按成交额比例）----
        internet_fee = -0.1 * trade_count
        trade_fee_rate = -0.000045 * trade_notional
        trade_fee_val = round(internet_fee + trade_fee_rate, 4)

        results.append({
            'SecurityID': sid,
            'name': name,
            'hold_pnl': round(hold_pnl_val, 2),
            'trade_pnl': round(trade_pnl_val, 2),
            'trade_fee': trade_fee_val,
        })

    return results


def build_full_pnl_sequence():
    """
    遍历所有交易日，构建完整 PnL 序列。
    自动检测连续交易日（跳过非交易日间隔）。
    """
    pos_files = list_position_files()
    all_dates = [extract_date_from_filename(f) for f in pos_files]
    all_dates = sorted([d for d in all_dates if d])

    print(f"发现 {len(all_dates)} 个交易日: {all_dates[0]} ~ {all_dates[-1]}")

    results = []
    for i, today_str in enumerate(all_dates):
        last_str = all_dates[i - 1] if i > 0 else None
        result = calc_daily_pnl(today_str, last_str)
        if result is None:
            continue
        date_fmt = f"{today_str[:4]}-{today_str[4:6]}-{today_str[6:8]}"
        result['date'] = date_fmt
        results.append(result)

    df = pd.DataFrame(results)
    # 按 date 排序
    df = df.sort_values('date').reset_index(drop=True)

    # 计算累计 PnL 和净值
    df['cum_pnl'] = df['total_pnl'].cumsum()
    INITIAL_CAPITAL = 500_000
    df['net_value'] = INITIAL_CAPITAL + df['cum_pnl']
    df['return_pct'] = (df['net_value'] / INITIAL_CAPITAL - 1) * 100
    # 回撤
    df['peak'] = df['net_value'].cummax()
    df['drawdown'] = ((df['net_value'] - df['peak']) / df['peak']) * 100
    # 日收益率
    df['daily_return'] = df['total_pnl'] / df['net_value'].shift(1).fillna(INITIAL_CAPITAL) * 100

    print(f"PnL 序列已构建: {len(df)} 个交易日")
    return df


def load_existing_pnl_csv():
    """读取已有的 pnl_grid.csv 作为对比基准"""
    if os.path.exists(PNL_CSV):
        df = pd.read_csv(PNL_CSV)
        df['date'] = df['date'].astype(str)
        return df.sort_values('date').reset_index(drop=True)
    return None


if __name__ == '__main__':
    # 构建完整 PnL 序列
    pnl_df = build_full_pnl_sequence()

    # 保存
    output_path = r"C:\Users\Administrator\WorkBuddy\Claw\lazypigquant\pnl_series.csv"
    pnl_df.to_csv(output_path, index=False)
    print(f"\nPnL 序列已保存到: {output_path}")
    print(pnl_df[['date', 'hold_pnl', 'trade_pnl', 'trade_fee', 'total_pnl', 'return_pct']].to_string(index=False))
