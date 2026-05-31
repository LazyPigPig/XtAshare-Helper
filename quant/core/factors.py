"""
多因子计算模块

因子列表：
  动量类：
    mom_5   — 5日动量（近5日收益率）
    mom_20  — 20日动量
    mom_60  — 60日动量
  均值回归类：
    rsi_14  — 14日RSI
  趋势类：
    ma_cross — 短期均线/长期均线比值（5MA / 60MA）
    macd_sig — MACD柱状值（DIF - DEA）
  波动类：
    vol_20  — 20日历史波动率（年化）
    atr_14  — 14日ATR / 收盘价（相对ATR）
  量价类：
    vr_20   — 20日量比（当日成交量 / 20日均量）
    amihud  — Amihud非流动性指标（|收益率| / 成交额, 20日均值）
  综合技术：
    williams_r — 威廉指标(14日)
"""

import numpy as np
import pandas as pd


def _pct(close: pd.Series, n: int) -> pd.Series:
    return close.pct_change(n)


def calc_momentum(close: pd.Series) -> pd.DataFrame:
    return pd.DataFrame({
        "mom_5":  _pct(close, 5),
        "mom_20": _pct(close, 20),
        "mom_60": _pct(close, 60),
    })


def calc_rsi(close: pd.Series, period: int = 14) -> pd.Series:
    delta = close.diff()
    gain = delta.clip(lower=0).rolling(period).mean()
    loss = (-delta.clip(upper=0)).rolling(period).mean()
    rs = gain / loss.replace(0, np.nan)
    rsi = 100 - 100 / (1 + rs)
    return rsi.rename("rsi_14")


def calc_ma_cross(close: pd.Series) -> pd.Series:
    ma5  = close.rolling(5).mean()
    ma60 = close.rolling(60).mean()
    return (ma5 / ma60 - 1).rename("ma_cross")


def calc_macd(close: pd.Series,
              fast: int = 12, slow: int = 26, signal: int = 9) -> pd.Series:
    ema_fast = close.ewm(span=fast, adjust=False).mean()
    ema_slow = close.ewm(span=slow, adjust=False).mean()
    dif = ema_fast - ema_slow
    dea = dif.ewm(span=signal, adjust=False).mean()
    return (dif - dea).rename("macd_sig")


def calc_volatility(close: pd.Series, period: int = 20) -> pd.Series:
    log_ret = np.log(close / close.shift(1))
    vol = log_ret.rolling(period).std() * np.sqrt(252)
    return vol.rename("vol_20")


def calc_atr(high: pd.Series, low: pd.Series,
             close: pd.Series, period: int = 14) -> pd.Series:
    tr = pd.concat([
        high - low,
        (high - close.shift(1)).abs(),
        (low  - close.shift(1)).abs(),
    ], axis=1).max(axis=1)
    atr = tr.rolling(period).mean() / close
    return atr.rename("atr_14")


def calc_volume_ratio(volume: pd.Series, period: int = 20) -> pd.Series:
    avg_vol = volume.rolling(period).mean()
    return (volume / avg_vol).rename("vr_20")


def calc_amihud(close: pd.Series, amount: pd.Series,
                period: int = 20) -> pd.Series:
    ret = close.pct_change().abs()
    illiq = (ret / amount.replace(0, np.nan)).rolling(period).mean()
    return illiq.rename("amihud")


def calc_williams_r(high: pd.Series, low: pd.Series,
                    close: pd.Series, period: int = 14) -> pd.Series:
    hh = high.rolling(period).max()
    ll = low.rolling(period).min()
    wr = (hh - close) / (hh - ll + 1e-10) * (-100)
    return wr.rename("williams_r")


def calc_all_factors(df_single: pd.DataFrame) -> pd.DataFrame:
    """
    对单只标的的 OHLCV DataFrame 计算所有因子。
    df_single 需含列: open, high, low, close, volume, amount
    """
    c = df_single["close"]
    h = df_single["high"]
    l = df_single["low"]
    v = df_single["volume"]
    a = df_single["amount"]

    factors = pd.concat([
        calc_momentum(c),
        calc_rsi(c),
        calc_ma_cross(c),
        calc_macd(c),
        calc_volatility(c),
        calc_atr(h, l, c),
        calc_volume_ratio(v),
        calc_amihud(c, a),
        calc_williams_r(h, l, c),
    ], axis=1)

    return factors


def calc_factors_all_codes(price_df: pd.DataFrame) -> pd.DataFrame:
    """
    对多标的宽表计算因子。
    price_df: MultiIndex (code, timetag)
    返回: MultiIndex (code, timetag) 的因子 DataFrame
    """
    results = []
    for code, grp in price_df.groupby(level="code"):
        grp_reset = grp.droplevel("code")
        factors = calc_all_factors(grp_reset)
        factors.index = pd.MultiIndex.from_product(
            [[code], factors.index], names=["code", "timetag"]
        )
        results.append(factors)

    return pd.concat(results).sort_index()
