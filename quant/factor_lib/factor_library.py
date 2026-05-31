"""
因子库持久化模块

每次 GP 训练后，对每个挖掘出的因子计算：
  - IC（Information Coefficient）：因子值与未来收益的 Spearman 相关
  - ICIR = mean(IC) / std(IC)
  - 胜率
  - 因子表达式

只保留 IC 均值 > 阈值 且 ICIR > 阈值 的因子，存入 JSON 因子库。
"""

import json
import os
import numpy as np
import pandas as pd
from scipy.stats import spearmanr
from datetime import datetime

FACTOR_DB_PATH = os.path.join(os.path.dirname(__file__), "factor_library.json")


def eval_factor_ic(factor_vals: np.ndarray,
                   future_ret: np.ndarray,
                   min_samples: int = 30) -> dict:
    """
    计算单个因子的 IC 序列。
    factor_vals : (n_dates, n_codes) 因子截面值
    future_ret  : (n_dates, n_codes) 对应未来收益
    返回: {'ic_mean', 'ic_std', 'icir', 'win_rate', 'ic_series'}
    """
    ic_list = []
    for i in range(len(factor_vals)):
        f = factor_vals[i]
        r = future_ret[i]
        mask = ~(np.isnan(f) | np.isnan(r))
        if mask.sum() < min_samples:
            continue
        corr, _ = spearmanr(f[mask], r[mask])
        if not np.isnan(corr):
            ic_list.append(corr)

    if len(ic_list) < 5:
        return {"ic_mean": 0, "ic_std": 1, "icir": 0, "win_rate": 0, "ic_series": []}

    ic_arr = np.array(ic_list)
    ic_mean = float(np.mean(ic_arr))
    ic_std  = float(np.std(ic_arr) + 1e-8)
    icir    = ic_mean / ic_std
    win_rate = float((ic_arr > 0).mean())
    return {
        "ic_mean":  round(ic_mean, 5),
        "ic_std":   round(ic_std,  5),
        "icir":     round(icir,    4),
        "win_rate": round(win_rate,4),
        "ic_series": [round(x, 5) for x in ic_list],
    }


def load_factor_library() -> list[dict]:
    if not os.path.exists(FACTOR_DB_PATH):
        return []
    with open(FACTOR_DB_PATH, "r", encoding="utf-8") as f:
        return json.load(f)


def save_factor_library(factors: list[dict]):
    with open(FACTOR_DB_PATH, "w", encoding="utf-8") as f:
        json.dump(factors, f, ensure_ascii=False, indent=2)


def add_factors(new_factors: list[dict],
                ic_threshold: float = 0.02,
                icir_threshold: float = 0.3,
                dedup: bool = True) -> tuple[list[dict], list[dict]]:
    """
    将新因子加入因子库，过滤低质量因子，去重。
    返回: (更新后的因子库, 本次新增的因子)
    """
    library = load_factor_library()
    existing_exprs = {f["expression"] for f in library}

    added = []
    for fac in new_factors:
        # 质量过滤
        if abs(fac.get("ic_mean", 0)) < ic_threshold:
            continue
        if abs(fac.get("icir", 0)) < icir_threshold:
            continue
        # 去重
        if dedup and fac["expression"] in existing_exprs:
            continue
        fac["added_at"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        library.append(fac)
        existing_exprs.add(fac["expression"])
        added.append(fac)

    # 按 |ICIR| 降序排列
    library.sort(key=lambda x: abs(x.get("icir", 0)), reverse=True)
    save_factor_library(library)
    return library, added


def print_library_summary():
    library = load_factor_library()
    if not library:
        print("  因子库为空")
        return
    print(f"\n  ── 因子库摘要（共 {len(library)} 个因子）──")
    print(f"  {'#':<4} {'ICIR':>7} {'IC均值':>8} {'胜率':>7}  表达式")
    print(f"  {'─'*70}")
    for i, f in enumerate(library[:30], 1):
        print(f"  {i:<4} {f['icir']:>7.4f} {f['ic_mean']:>8.5f} {f['win_rate']:>7.3f}  {f['expression'][:60]}")
    if len(library) > 30:
        print(f"  ... 共 {len(library)} 个，仅显示前30")
