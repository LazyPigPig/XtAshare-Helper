"""
gplearn 量价因子挖掘模块

设计思路：
  1. 构造原始特征（时序滚动窗口内的量价衍生变量）
  2. 用 gplearn SymbolicTransformer 在训练窗口内
     自动搜索能预测"未来N日收益"的非线性表达式
  3. 输出挖掘到的因子表达式 + 每日截面因子值
"""

import numpy as np
import pandas as pd
from gplearn.genetic import SymbolicTransformer
from gplearn.functions import make_function
import warnings
warnings.filterwarnings("ignore")


# ── 自定义安全运算函数（防除零/log负数） ───────────────────────
def _safe_div(x1, x2):
    with np.errstate(divide='ignore', invalid='ignore'):
        return np.where(np.abs(x2) > 1e-8, x1 / x2, 1.0)

def _safe_log(x):
    with np.errstate(divide='ignore', invalid='ignore'):
        return np.where(x > 1e-8, np.log(x), 0.0)

def _safe_sqrt(x):
    return np.sqrt(np.abs(x))

def _ts_rank(x):
    """时序排名（归一化到[0,1]）"""
    from scipy.stats import rankdata
    return rankdata(x) / len(x)

safe_div  = make_function(function=_safe_div,  name='safe_div',  arity=2)
safe_log  = make_function(function=_safe_log,  name='safe_log',  arity=1)
safe_sqrt = make_function(function=_safe_sqrt, name='safe_sqrt', arity=1)


# ── 原始特征构造 ────────────────────────────────────────────────
WINDOWS = [5, 10, 20]   # 滚动窗口

def build_raw_features(df: pd.DataFrame) -> pd.DataFrame:
    """
    对单只标的构造量价原始特征。
    df: 含 open/high/low/close/volume/amount，index=timetag
    返回: 特征 DataFrame，行数与 df 相同
    """
    c = df["close"]
    h = df["high"]
    l = df["low"]
    o = df["open"]
    v = df["volume"]
    a = df["amount"]

    feats = {}

    # 基础收益与振幅
    feats["ret1"]    = c.pct_change(1)
    feats["hl_ratio"] = (h - l) / (c.shift(1) + 1e-8)
    feats["co_ratio"] = (c - o) / (o + 1e-8)

    # 量价相关
    feats["vwap"]    = (a / (v + 1e-8))         # 成交均价
    feats["vwap_r"]  = c / (a / (v + 1e-8) + 1e-8) - 1

    for w in WINDOWS:
        # 动量
        feats[f"mom_{w}"]   = c.pct_change(w)
        # 均值偏离
        feats[f"ma_dev_{w}"] = c / (c.rolling(w).mean() + 1e-8) - 1
        # 波动
        feats[f"std_{w}"]   = c.pct_change().rolling(w).std()
        # 量比
        feats[f"vr_{w}"]    = v / (v.rolling(w).mean() + 1e-8)
        # 换手率（相对）
        feats[f"tvr_{w}"]   = a.rolling(w).sum() / (a.rolling(w).mean() * w + 1e-8)
        # 高低价位置
        feats[f"pos_{w}"]   = (c - l.rolling(w).min()) / (
                                h.rolling(w).max() - l.rolling(w).min() + 1e-8)

    return pd.DataFrame(feats, index=df.index)


# ── 目标变量：未来N日收益率（截面排名） ────────────────────────
def build_target(close_wide: pd.DataFrame, forward: int = 5) -> pd.DataFrame:
    """
    forward: 预测未来N日收益
    返回截面排名（每日各标的收益的分位数），去除前瞻偏差
    """
    fwd_ret = close_wide.shift(-forward) / close_wide - 1
    # 截面排名归一化
    rank = fwd_ret.rank(axis=1, pct=True)
    return rank


# ── gplearn 因子挖掘 ─────────────────────────────────────────────
class GPFactorMiner:
    """
    用 gplearn 在训练集上挖掘量价因子表达式。

    参数：
      n_components  : 保留的因子数
      generations   : 遗传算法迭代代数
      population_sz : 种群大小
      train_window  : 训练集天数（滚动扩展窗口）
      forward_days  : 预测未来N日收益
    """

    def __init__(self,
                 n_components: int = 5,
                 generations: int = 10,
                 population_size: int = 500,
                 forward_days: int = 5,
                 n_jobs: int = 1,
                 random_state: int = 42):
        self.n_components   = n_components
        self.generations    = generations
        self.population_size = population_size
        self.forward_days   = forward_days
        self.n_jobs         = n_jobs
        self.random_state   = random_state
        self._transformer   = None
        self._feature_names = None

    def _make_transformer(self):
        return SymbolicTransformer(
            generations      = self.generations,
            population_size  = self.population_size,
            hall_of_fame     = max(20, self.n_components * 4),
            n_components     = self.n_components,
            function_set     = ("add", "sub", "mul", safe_div,
                                safe_log, safe_sqrt, "abs", "neg",
                                "max", "min"),
            metric           = "spearman",   # 用Spearman相关系数做适应度
            parsimony_coefficient = 0.001,
            max_samples      = 0.8,
            verbose          = 1,            # 打印每代进度，防止超时
            random_state     = self.random_state,
            n_jobs           = self.n_jobs,
        )

    def fit(self,
            X: np.ndarray,
            y: np.ndarray,
            feature_names: list[str] | None = None):
        """
        X: (n_samples, n_features) 原始特征（已去NaN）
        y: (n_samples,) 目标变量（未来收益排名）
        """
        self._transformer   = self._make_transformer()
        self._feature_names = feature_names
        self._transformer.fit(X, y)
        return self

    def transform(self, X: np.ndarray) -> np.ndarray:
        """返回 (n_samples, n_components) 因子值"""
        return self._transformer.transform(X)

    @property
    def programs(self):
        """返回挖掘到的因子表达式列表"""
        if self._transformer is None:
            return []
        return self._transformer._best_programs

    def factor_formulas(self) -> list[str]:
        """打印所有因子表达式"""
        if not self.programs:
            return []
        names = self._feature_names or [f"x{i}" for i in range(100)]
        formulas = []
        for i, prog in enumerate(self.programs):
            expr = str(prog)
            # 替换 X0, X1... 为实际特征名
            for j, name in enumerate(names):
                expr = expr.replace(f"X{j}", name)
            formulas.append(f"GP_factor_{i+1}: {expr}")
        return formulas
