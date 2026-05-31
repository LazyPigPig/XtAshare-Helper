"""
因子库表达式求值模块

把 factor_library.json 里的 GP 因子表达式（prefix notation）
解析后在任意截面数据上快速求值。

GP表达式格式示例：
  max(co_ratio2, safe_div(safe_log(co_ratio2), sub(neg(mom_5), co_ratio2)))

特征命名规则：
  - co_ratio{n} : n日开收比滚动均值（n不写=当日）
  - hl_ratio{n} : n日高低比滚动均值
  - mom_{n}     : n日动量
  - ma_dev_{n}  : n日均线偏离
  - std_{n}     : n日收益率标准差
  - vr_{n}      : n日量比
  - tvr_{n}     : n日换手率比
  - pos_{n}     : n日价格位置
  - ret1        : 1日收益率
  - vwap_r      : VWAP偏离
"""

import re
import numpy as np
import pandas as pd


# ── 安全函数（与 gp_miner 完全一致） ────────────────────────────
def _safe_div(x1, x2):
    with np.errstate(divide='ignore', invalid='ignore'):
        return np.where(np.abs(x2) > 1e-8, x1 / x2, 1.0)

def _safe_log(x):
    with np.errstate(divide='ignore', invalid='ignore'):
        return np.where(np.abs(x) > 1e-8, np.log(np.abs(x)), 0.0)

def _safe_sqrt(x):
    return np.sqrt(np.abs(x))


# ── 递归表达式解析器 ──────────────────────────────────────────
class ExprEvaluator:
    """
    将 GP 前缀函数表达式解析为可调用对象。
    每次 call(feature_dict) 时返回 np.ndarray（每个标的一个值）。

    feature_dict: {feature_name: np.ndarray(n_codes,)}
    """

    _FUNCS = {
        "add":       lambda a, b: a + b,
        "sub":       lambda a, b: a - b,
        "mul":       lambda a, b: a * b,
        "max":       lambda a, b: np.maximum(a, b),
        "min":       lambda a, b: np.minimum(a, b),
        "neg":       lambda a:    -a,
        "abs":       lambda a:    np.abs(a),
        "safe_div":  lambda a, b: _safe_div(a, b),
        "safe_log":  lambda a:    _safe_log(a),
        "safe_sqrt": lambda a:    _safe_sqrt(a),
        "log":       lambda a:    _safe_log(a),
        "sqrt":      lambda a:    _safe_sqrt(a),
    }

    def __init__(self, expression: str):
        self.expression = expression.strip()
        self._tokens = self._tokenize(self.expression)
        self._pos = 0

    # ── 词法分析 ────────────────────────────────────────────────
    @staticmethod
    def _tokenize(expr: str) -> list:
        token_pattern = re.compile(
            r'[A-Za-z_][A-Za-z_0-9]*'   # 标识符/函数名
            r'|[-+]?(?:\d+\.\d*|\.\d+|\d+)'  # 数字（含小数/负数）
            r'|[(),]'                    # 括号与逗号
        )
        return token_pattern.findall(expr)

    def _parse(self, feat: dict) -> np.ndarray:
        tok = self._tokens[self._pos]

        # 数字常量
        try:
            val = float(tok)
            self._pos += 1
            # 广播为与特征同形的数组
            n = next(iter(feat.values())).shape[0] if feat else 1
            return np.full(n, val)
        except ValueError:
            pass

        # 函数调用
        if tok in self._FUNCS:
            func = self._FUNCS[tok]
            self._pos += 1                  # 函数名
            assert self._tokens[self._pos] == '(', f"期望'('，遇到'{self._tokens[self._pos]}'"
            self._pos += 1                  # '('
            args = []
            while self._tokens[self._pos] != ')':
                args.append(self._parse(feat))
                if self._tokens[self._pos] == ',':
                    self._pos += 1          # ','
            self._pos += 1                  # ')'
            return func(*args)

        # 特征名
        if tok in feat:
            self._pos += 1
            return feat[tok]

        raise ValueError(f"未知 token: {tok!r}  (表达式: {self.expression[:60]})")

    def __call__(self, feature_dict: dict) -> np.ndarray:
        self._pos = 0
        result = self._parse(feature_dict)
        # 清理无穷/极大值
        result = np.where(np.isfinite(result), result, np.nan)
        return result


# ── 为 GP 表达式中用到的滚动特征补充命名 ───────────────────────
# GP 表达式里出现 co_ratio2, hl_ratio6 等（带数字后缀），
# 需要在特征字典里提供对应的列
# build_raw_features() 目前只生成 co_ratio（无后缀）和固定 WINDOWS
# 我们在这里统一用原始 OHLCV 宽表构建完整特征字典。

EXTRA_WINDOWS = [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 15, 20]

def build_full_features_for_code(df: pd.DataFrame) -> pd.DataFrame:
    """
    对单只标的构造完整特征（含带数字后缀的特征名）。
    df: 含 open/high/low/close/volume/amount，index=timetag（已排序）
    """
    c = df["close"]
    h = df["high"]
    l = df["low"]
    o = df["open"]
    v = df["volume"]
    a = df["amount"]

    feats = {}

    # 基础单日特征（无后缀）
    feats["ret1"]     = c.pct_change(1)
    hl_daily          = (h - l) / (c.shift(1) + 1e-8)
    co_daily          = (c - o) / (o + 1e-8)
    feats["hl_ratio"] = hl_daily
    feats["co_ratio"] = co_daily
    # co_ratio0 / hl_ratio0 = 当日值（不滚动）
    feats["co_ratio0"] = co_daily
    feats["hl_ratio0"] = hl_daily
    # co_ratio1 / hl_ratio1 = 当日值别名
    feats["co_ratio1"] = co_daily
    feats["hl_ratio1"] = hl_daily
    vwap_val           = a / (v + 1e-8)
    feats["vwap"]      = vwap_val            # 成交均价（绝对值）
    feats["vwap_r"]    = c / (vwap_val + 1e-8) - 1

    for w in EXTRA_WINDOWS:
        tag = str(w) if w > 1 else ""

        # 动量
        feats[f"mom_{w}"]      = c.pct_change(w)
        # 高低振幅比（w日均值）
        hl_daily = (h - l) / (c.shift(1) + 1e-8)
        feats[f"hl_ratio{tag}"] = hl_daily.rolling(w).mean() if w > 1 else hl_daily
        # 开收比（w日均值）
        co_daily = (c - o) / (o + 1e-8)
        feats[f"co_ratio{tag}"] = co_daily.rolling(w).mean() if w > 1 else co_daily
        # 均线偏离
        feats[f"ma_dev_{w}"]   = c / (c.rolling(w).mean() + 1e-8) - 1
        # 波动率
        feats[f"std_{w}"]      = c.pct_change().rolling(w).std()
        # 量比
        feats[f"vr_{w}"]       = v / (v.rolling(w).mean() + 1e-8)
        # 换手率比
        feats[f"tvr_{w}"]      = a.rolling(w).sum() / (a.rolling(w).mean() * w + 1e-8)
        # 价格位置
        feats[f"pos_{w}"]      = (c - l.rolling(w).min()) / (
                                   h.rolling(w).max() - l.rolling(w).min() + 1e-8)

    # 别名兼容（无数字后缀的也提供 w=1 版）
    feats["hl_ratio"] = feats["hl_ratio"]  # 已在上面设置
    feats["co_ratio"] = feats["co_ratio"]

    return pd.DataFrame(feats, index=df.index)


def _make_full_dummy(n: int = 3) -> dict:
    """生成覆盖所有可能特征名的 dummy 字典（用于冒烟测试）"""
    dummy = {}
    base_val = np.ones(n) * 1.001
    # 基础特征（无后缀或 w=1）
    for name in ["ret1", "hl_ratio", "co_ratio", "vwap", "vwap_r"]:
        dummy[name] = base_val.copy()
    # 带数字后缀的滚动特征，覆盖 0~20
    for w in range(0, 21):
        tag = str(w)
        for prefix in ["hl_ratio", "co_ratio", "mom_", "ma_dev_", "std_",
                        "vr_", "tvr_", "pos_"]:
            if prefix.endswith("_"):
                dummy[f"{prefix}{w}"] = base_val.copy()
            else:
                dummy[f"{prefix}{tag}"] = base_val.copy()
    return dummy


def build_library_evaluators(library: list[dict]) -> list[dict]:
    """
    对因子库中的每个因子构造 ExprEvaluator，过滤解析失败的。
    返回带 evaluator 的因子列表，每项含：
      expression, ic_mean, icir, win_rate, evaluator
    """
    dummy = _make_full_dummy()
    valid = []
    for fac in library:
        expr = fac["expression"]
        try:
            ev = ExprEvaluator(expr)
            # 冒烟测试（用全量特征名）
            _ = ev(dummy)
            fac_copy = dict(fac)
            fac_copy["evaluator"] = ev
            valid.append(fac_copy)
        except Exception as e:
            print(f"  [SKIP] 解析失败: {expr[:50]} → {e}")
    return valid
