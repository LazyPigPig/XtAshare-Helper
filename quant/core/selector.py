"""
因子合成与选股排名模块

流程：
  1. 截面标准化（rank → z-score）
  2. 缺失值处理
  3. 方向修正（低值好因子取反）
  4. 等权或加权合成综合得分
  5. 按得分排名选出 Top-N
"""

import numpy as np
import pandas as pd
from scipy.stats import rankdata


# 因子方向：True=越大越好，False=越小越好
FACTOR_DIRECTION = {
    "mom_5":      True,
    "mom_20":     True,
    "mom_60":     True,
    "rsi_14":     True,
    "ma_cross":   True,
    "macd_sig":   True,
    "vol_20":     False,   # 波动率越低越好
    "atr_14":     False,   # ATR越低越好
    "vr_20":      True,
    "amihud":     False,   # 非流动性越低越好
    "williams_r": True,    # 越接近0（-0）越强势
}

# 默认因子权重（等权）
DEFAULT_WEIGHTS = {k: 1.0 for k in FACTOR_DIRECTION}


def cross_section_normalize(factor_series: pd.Series) -> pd.Series:
    """截面 rank z-score 标准化"""
    valid = factor_series.dropna()
    if len(valid) < 3:
        return factor_series * np.nan
    ranks = rankdata(valid, method="average")
    z = (ranks - ranks.mean()) / (ranks.std() + 1e-10)
    result = factor_series.copy() * np.nan
    result.loc[valid.index] = z
    return result


def build_score(factor_df: pd.DataFrame,
                weights: dict | None = None,
                fill_method: str = "zero") -> pd.Series:
    """
    对单个截面日期的因子 DataFrame 构造综合得分。

    factor_df : (n_codes, n_factors)
    weights   : 各因子权重字典，None 则等权
    fill_method: 缺失值处理 'zero'=填0 / 'drop'=丢弃该标的
    返回: Series(code -> score)
    """
    if weights is None:
        weights = DEFAULT_WEIGHTS

    normed = pd.DataFrame(index=factor_df.index)
    for col in factor_df.columns:
        direction = FACTOR_DIRECTION.get(col, True)
        z = cross_section_normalize(factor_df[col])
        normed[col] = z if direction else -z

    w = pd.Series({c: weights.get(c, 1.0) for c in normed.columns})
    w = w / w.sum()

    if fill_method == "zero":
        filled = normed.fillna(0)
    else:
        filled = normed.dropna()

    score = filled.mul(w).sum(axis=1)
    return score.rename("score")


def select_topn(score: pd.Series, n: int = 10,
                ascending: bool = False) -> pd.Index:
    """返回得分最高（或最低）的 n 个 code"""
    return score.nlargest(n).index if not ascending else score.nsmallest(n).index


def run_cross_section(factor_df_date: pd.DataFrame,
                      topn: int = 10,
                      weights: dict | None = None) -> pd.DataFrame:
    """
    单截面日期完整流程：计算得分 + 选出 TopN。

    factor_df_date: (n_codes, n_factors)，已去掉日期维度
    返回: DataFrame(code, score, rank)
    """
    score = build_score(factor_df_date, weights=weights)
    result = score.sort_values(ascending=False).reset_index()
    result.columns = ["code", "score"]
    result["rank"] = range(1, len(result) + 1)
    result["selected"] = result["rank"] <= topn
    return result


def rolling_selection(factor_df: pd.DataFrame,
                      rebalance_freq: str = "ME",
                      topn: int = 10,
                      weights: dict | None = None) -> pd.DataFrame:
    """
    按调仓频率滚动选股。

    factor_df: MultiIndex(code, timetag) 的因子宽表
    rebalance_freq: pandas offset alias，'ME'=月末, 'QE'=季末, 'W'=周
    返回: DataFrame(timetag, code, score, rank, selected)
    """
    # 取出调仓日期（按频率取每个区间最后一个交易日）
    all_dates = factor_df.index.get_level_values("timetag").unique().sort_values()
    rebal_dates = all_dates.to_series().resample(rebalance_freq).last().dropna().values

    records = []
    for dt in rebal_dates:
        try:
            day_factors = factor_df.xs(dt, level="timetag")
        except KeyError:
            continue
        if day_factors.empty:
            continue
        res = run_cross_section(day_factors, topn=topn, weights=weights)
        res.insert(0, "timetag", dt)
        records.append(res)

    if not records:
        return pd.DataFrame()
    return pd.concat(records, ignore_index=True)
