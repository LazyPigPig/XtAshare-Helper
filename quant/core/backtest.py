"""
回测与绩效评估模块

策略逻辑：
  - 按调仓日期持有 Top-N 等权组合
  - 下一调仓日换仓
  - 基准：全体标的等权组合

指标：
  年化收益、年化波动、夏普比率、最大回撤、
  卡玛比率、胜率、月度超额收益
"""

import numpy as np
import pandas as pd


def _annualize(ret_series: pd.Series, freq: int = 252) -> float:
    total = (1 + ret_series).prod()
    n_years = len(ret_series) / freq
    return float(total ** (1 / n_years) - 1) if n_years > 0 else 0.0


def _max_drawdown(nav: pd.Series) -> float:
    roll_max = nav.cummax()
    drawdown = nav / roll_max - 1
    return float(drawdown.min())


def _sharpe(ret_series: pd.Series, rf: float = 0.0,
            freq: int = 252) -> float:
    excess = ret_series - rf / freq
    std = excess.std()
    if std == 0:
        return 0.0
    return float(excess.mean() / std * np.sqrt(freq))


def _calmar(ann_ret: float, mdd: float) -> float:
    return ann_ret / abs(mdd) if mdd != 0 else np.nan


def build_portfolio_returns(selection_df: pd.DataFrame,
                             price_df: pd.DataFrame) -> pd.DataFrame:
    """
    根据选股结果和价格数据，计算组合每日净值。

    selection_df : rolling_selection 输出，含 timetag / code / selected
    price_df     : MultiIndex(code, timetag) 价格表
    返回         : DataFrame(timetag, port_ret, bench_ret)
    """
    close_wide = (
        price_df["close"]
        .unstack(level="code")
        .sort_index()
    )
    daily_ret = close_wide.pct_change()

    rebal_dates = sorted(selection_df["timetag"].unique())
    selected_map = {}
    for dt in rebal_dates:
        chosen = selection_df.loc[
            (selection_df["timetag"] == dt) & selection_df["selected"],
            "code"
        ].tolist()
        selected_map[pd.Timestamp(dt)] = chosen

    # 对每个调仓区间，计算持有期内每日收益
    records = []
    rebal_ts = sorted(selected_map.keys())
    all_dates = daily_ret.index

    for i, start in enumerate(rebal_ts):
        end = rebal_ts[i + 1] if i + 1 < len(rebal_ts) else all_dates[-1]
        codes = selected_map[start]
        if not codes:
            continue
        mask = (all_dates > start) & (all_dates <= end)
        period_ret = daily_ret.loc[mask]
        valid_codes = [c for c in codes if c in period_ret.columns]
        if not valid_codes:
            continue
        port_ret = period_ret[valid_codes].mean(axis=1)
        bench_ret = daily_ret.loc[mask].mean(axis=1)
        tmp = pd.DataFrame({"port_ret": port_ret, "bench_ret": bench_ret})
        records.append(tmp)

    if not records:
        return pd.DataFrame()

    result = pd.concat(records).sort_index()
    result.index.name = "timetag"
    return result


def calc_metrics(port_ret_df: pd.DataFrame,
                 freq: int = 252) -> dict:
    """
    计算策略与基准的绩效指标。
    """
    p = port_ret_df["port_ret"].dropna()
    b = port_ret_df["bench_ret"].dropna()
    common = p.index.intersection(b.index)
    p, b = p[common], b[common]

    nav_p = (1 + p).cumprod()
    nav_b = (1 + b).cumprod()
    excess = p - b

    ann_p   = _annualize(p, freq)
    ann_b   = _annualize(b, freq)
    mdd_p   = _max_drawdown(nav_p)
    mdd_b   = _max_drawdown(nav_b)
    sharpe_p = _sharpe(p, freq=freq)
    sharpe_b = _sharpe(b, freq=freq)
    calmar_p = _calmar(ann_p, mdd_p)

    win_rate = float((excess > 0).mean())

    monthly_excess = (
        (1 + excess).resample("ME").prod() - 1
    ).rename("monthly_excess")

    return {
        "ann_return_port":   round(ann_p,    4),
        "ann_return_bench":  round(ann_b,    4),
        "ann_vol_port":      round(p.std() * np.sqrt(freq), 4),
        "sharpe_port":       round(sharpe_p, 4),
        "sharpe_bench":      round(sharpe_b, 4),
        "max_drawdown_port": round(mdd_p,   4),
        "max_drawdown_bench":round(mdd_b,   4),
        "calmar_port":       round(calmar_p, 4),
        "win_rate_daily":    round(win_rate, 4),
        "nav_port":          nav_p,
        "nav_bench":         nav_b,
        "monthly_excess":    monthly_excess,
    }
