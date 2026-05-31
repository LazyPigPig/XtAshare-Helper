"""
基于因子库的日频调仓回测主程序

流程：
  1. 加载 factor_library.json（已训练好的 GP 因子）
  2. 对每只标的预计算全量特征
  3. 每个交易日：
       - 对全部标的求每个因子值（截面）
       - 按 |ICIR| 加权合成综合得分
       - 选 TopN 等权持仓，次日收益
  4. 绩效评估 + HTML 报告
  5. 打印最新持仓

用法：
  py main_lib_backtest.py
  py main_lib_backtest.py --start 2021-01-01 --topn 15 --top_factors 10
  py main_lib_backtest.py --icir_weight  # 按ICIR加权（默认等权）
"""

import os, sys, time, warnings, argparse
import numpy as np
import pandas as pd
warnings.filterwarnings("ignore")

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
from core.db                        import load_index_price
from core.backtest                  import calc_metrics
from core.report                    import generate_report
from factor_lib.factor_library      import load_factor_library
from factor_lib.lib_evaluator       import (build_full_features_for_code,
                                             build_library_evaluators)


def cs_zscore(s: pd.Series) -> pd.Series:
    """截面 z-score 标准化"""
    mu, std = s.mean(), s.std()
    return (s - mu) / (std + 1e-8) if std > 1e-8 else s * 0


def run(args):
    print("=" * 66)
    print("  基于 GP 因子库的日频调仓回测")
    print("=" * 66)

    t0 = time.time()

    # ── 1. 加载因子库 ──────────────────────────────────────────
    print("\n[1/5] 加载因子库...")
    library = load_factor_library()
    if not library:
        print("  因子库为空，请先运行 main_gp_train.py")
        return

    # 按 |ICIR| 降序，取前 top_factors 个
    library_sorted = sorted(library, key=lambda x: abs(x.get("icir", 0)), reverse=True)
    library_top = library_sorted[:args.top_factors]
    print(f"  因子库共 {len(library)} 个因子，使用 Top {len(library_top)} 个：")
    for i, f in enumerate(library_top, 1):
        direction = "+" if f["icir"] > 0 else "-"
        print(f"    [{i:2d}] ICIR={f['icir']:+.4f}  IC={f['ic_mean']:+.5f}  "
              f"胜率={f['win_rate']:.3f}  {f['expression'][:55]}")

    evaluators = build_library_evaluators(library_top)
    if not evaluators:
        print("  所有因子解析失败，退出。")
        return
    print(f"  成功解析 {len(evaluators)} 个因子")

    # ICIR 加权（若 --icir_weight，否则等权）
    if args.icir_weight:
        raw_w = np.array([abs(f["icir"]) for f in evaluators])
        factor_weights = raw_w / raw_w.sum()
        # 方向（icir<0的因子取反）
        factor_signs = np.array([1.0 if f["icir"] > 0 else -1.0 for f in evaluators])
        print(f"  加权方式：ICIR绝对值加权")
    else:
        factor_weights = np.ones(len(evaluators)) / len(evaluators)
        factor_signs   = np.array([1.0 if f["icir"] > 0 else -1.0 for f in evaluators])
        print(f"  加权方式：等权")

    # ── 2. 加载行情数据 ────────────────────────────────────────
    print(f"\n[2/5] 加载行情数据 ({args.start} ~ {args.end or '最新'})...")
    t1 = time.time()
    price_df = load_index_price(start=args.start, end=args.end)
    n_codes  = price_df.index.get_level_values("code").nunique()
    n_dates  = price_df.index.get_level_values("timetag").nunique()
    print(f"  {n_codes} 个标的，{n_dates} 个交易日  ({time.time()-t1:.1f}s)")

    close_wide  = price_df["close"].unstack("code").sort_index()
    open_wide   = price_df["open"].unstack("code").sort_index()
    high_wide   = price_df["high"].unstack("code").sort_index()
    low_wide    = price_df["low"].unstack("code").sort_index()
    volume_wide = price_df["volume"].unstack("code").sort_index()
    amount_wide = price_df["amount"].unstack("code").sort_index()
    all_dates   = close_wide.index

    # ── 3. 预计算全量特征 ───────────────────────────────────────
    print("\n[3/5] 预计算量价特征（含扩展窗口）...")
    t2 = time.time()
    feat_dict = {}
    MIN_HIST = 25   # 最少历史天数（最大滚动窗口=20）
    for code in close_wide.columns:
        tmp = pd.DataFrame({
            "open":   open_wide[code],
            "high":   high_wide[code],
            "low":    low_wide[code],
            "close":  close_wide[code],
            "volume": volume_wide[code],
            "amount": amount_wide[code],
        }).dropna()
        if len(tmp) < MIN_HIST:
            continue
        feat_dict[code] = build_full_features_for_code(tmp)

    valid_codes = list(feat_dict.keys())
    print(f"  有效标的 {len(valid_codes)} 个  ({time.time()-t2:.1f}s)")

    # ── 4. 日频截面推理 ────────────────────────────────────────
    print("\n[4/5] 日频截面打分 + 选股...")
    t3 = time.time()

    daily_port_ret  = []
    daily_bench_ret = []
    daily_selection = []

    START_OFFSET = 25    # 前25天跳过（特征warm-up）

    for i, dt in enumerate(all_dates):
        if i < START_OFFSET:
            continue
        if i + 1 >= len(all_dates):
            continue

        # 对每只标的：拼出特征字典（该日截面），求每个因子值
        code_scores = {}
        for code in valid_codes:
            feat_df = feat_dict[code]
            if dt not in feat_df.index:
                continue
            row = feat_df.loc[dt]
            if row.isna().any():
                continue
            feat_map = row.to_dict()   # {feature_name: scalar}
            # 把 scalar 包成 (1,) 数组给 evaluator
            feat_arr = {k: np.array([v]) for k, v in feat_map.items()}

            vals = []
            for ev, w, sign in zip(evaluators, factor_weights, factor_signs):
                try:
                    v = ev(feat_arr)[0]
                    if np.isfinite(v):
                        vals.append(sign * v * w)
                    else:
                        vals.append(0.0)
                except Exception:
                    vals.append(0.0)

            code_scores[code] = float(np.sum(vals))

        if len(code_scores) < args.topn * 2:
            continue

        # 截面标准化
        score_s  = cs_zscore(pd.Series(code_scores))
        selected = score_s.nlargest(args.topn).index.tolist()

        # 次日收益
        next_dt  = all_dates[i + 1]
        day_ret  = close_wide.pct_change().loc[next_dt]
        port_r   = day_ret[selected].mean()
        bench_r  = day_ret[valid_codes].mean()
        if pd.isna(port_r) or pd.isna(bench_r):
            continue

        daily_port_ret.append( {"timetag": next_dt, "port_ret":  port_r})
        daily_bench_ret.append({"timetag": next_dt, "bench_ret": bench_r})
        for rank_i, code in enumerate(selected, 1):
            daily_selection.append({
                "timetag": next_dt, "code": code,
                "score": float(score_s[code]), "rank": rank_i, "selected": True,
            })

        if i % 100 == 0:
            elapsed = time.time() - t3
            done    = i - START_OFFSET + 1
            total   = len(all_dates) - START_OFFSET
            eta     = elapsed / done * (total - done) if done > 0 else 0
            print(f"  [{dt.date()}] {done}/{total} 天  耗时{elapsed:.0f}s  ETA≈{eta:.0f}s")

    elapsed = time.time() - t3
    print(f"  推理完成，共 {len(daily_port_ret)} 个交易日  ({elapsed:.1f}s)")

    # ── 5. 绩效 + 报告 ─────────────────────────────────────────
    print("\n[5/5] 绩效统计与报告...")
    if not daily_port_ret:
        print("  无有效回测数据。")
        return

    port_df = pd.DataFrame(daily_port_ret).set_index("timetag")
    port_df["bench_ret"] = (pd.DataFrame(daily_bench_ret)
                            .set_index("timetag")["bench_ret"])
    port_df = port_df.dropna()

    metrics      = calc_metrics(port_df)
    selection_df = pd.DataFrame(daily_selection)

    print("\n" + "─" * 52)
    print("  绩效摘要（GP因子库，日频调仓）")
    print("─" * 52)
    print(f"  组合年化收益  : {metrics['ann_return_port']*100:+.2f}%")
    print(f"  基准年化收益  : {metrics['ann_return_bench']*100:+.2f}%")
    print(f"  年化超额收益  : {(metrics['ann_return_port']-metrics['ann_return_bench'])*100:+.2f}%")
    print(f"  夏普比率      : {metrics['sharpe_port']:.3f}")
    print(f"  年化波动率    : {metrics['ann_vol_port']*100:.2f}%")
    print(f"  最大回撤      : {metrics['max_drawdown_port']*100:.2f}%")
    print(f"  卡玛比率      : {metrics['calmar_port']:.3f}")
    print(f"  日胜率        : {metrics['win_rate_daily']*100:.1f}%")
    print("─" * 52)

    # 打印最新持仓
    if len(selection_df):
        latest_date = selection_df["timetag"].max()
        latest = (selection_df[
                    (selection_df["timetag"] == latest_date) & selection_df["selected"]
                  ][["code", "score", "rank"]]
                  .sort_values("rank"))
        print(f"\n  最新持仓（{pd.Timestamp(latest_date).strftime('%Y-%m-%d')}）:")
        print(latest.to_string(index=False))

    # 生成报告
    output = os.path.join(os.path.dirname(__file__), args.output)
    config = dict(
        start=args.start,
        end=args.end or str(all_dates[-1].date()),
        rebalance_freq="日频调仓（因子库）",
        topn=args.topn,
        n_codes=len(valid_codes),
        n_factors=f"{len(evaluators)} GP库因子",
    )
    generate_report(metrics, selection_df,
                    price_df[[]].reset_index().set_index(["code", "timetag"]).reindex(columns=[]),
                    config, output)

    print(f"\n  总耗时：{time.time()-t0:.1f}s")
    print(f"  报告已保存：{os.path.abspath(output)}")
    print("=" * 66)


def parse_args():
    p = argparse.ArgumentParser(description="GP因子库日频回测")
    p.add_argument("--start",        default="2020-01-01", help="回测起始日期")
    p.add_argument("--end",          default=None,          help="回测结束日期（默认最新）")
    p.add_argument("--topn",         default=10, type=int,  help="每日持仓数量")
    p.add_argument("--top_factors",  default=15, type=int,  help="使用因子库前N个因子")
    p.add_argument("--icir_weight",  action="store_true",   help="按ICIR加权（默认等权）")
    p.add_argument("--output",       default="report_lib.html", help="输出报告文件名")
    return p.parse_args()


if __name__ == "__main__":
    run(parse_args())
