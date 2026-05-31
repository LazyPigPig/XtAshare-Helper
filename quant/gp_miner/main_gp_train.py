"""
GP 量价因子挖掘 + 因子入库 + 日频调仓回测

新增：
  - 每轮 GP 训练完成后，对每个因子计算 IC/ICIR
  - 达标因子自动写入 factor_library.json
  - 回测结束后输出因子库摘要
"""

import os, sys, time, warnings, argparse
import numpy as np
import pandas as pd
warnings.filterwarnings("ignore")

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
from core.db              import load_index_price
from gp_miner.gp_miner    import GPFactorMiner, build_raw_features, build_target
from core.backtest        import calc_metrics
from core.report          import generate_report
from factor_lib.factor_library import eval_factor_ic, add_factors, print_library_summary


def cs_zscore(s: pd.Series) -> pd.Series:
    mu, std = s.mean(), s.std()
    return (s - mu) / (std + 1e-8) if std > 1e-8 else s * 0


def evaluate_and_save_factors(gp_miner: GPFactorMiner,
                               feat_dict: dict,
                               train_dates: pd.DatetimeIndex,
                               close_wide: pd.DataFrame,
                               forward_days: int,
                               train_label: str):
    """训练完成后，评估每个GP因子的IC并存档好因子。"""
    valid_codes = list(feat_dict.keys())
    feat_names  = list(feat_dict[valid_codes[0]].columns)

    # 目标：各code在train_dates上的未来N日收益
    fwd_ret = (close_wide.shift(-forward_days) / close_wide - 1)

    # 对每个交易日，计算所有code的因子值 -> (n_dates, n_codes, n_gp)
    date_list = sorted(set(train_dates))
    n_gp = gp_miner.n_components

    fv = {g: [] for g in range(n_gp)}   # gp_idx -> list of (n_codes,) arrays
    fr = []                               # list of (n_codes,) future ret arrays
    code_arr = np.array(valid_codes)

    for dt in date_list:
        row_list, ret_list = [], []
        for code in valid_codes:
            feat_df = feat_dict[code]
            if dt not in feat_df.index:
                row_list.append(np.full(len(feat_names), np.nan))
                ret_list.append(np.nan)
            else:
                row_list.append(feat_df.loc[dt].values)
                ret_list.append(fwd_ret[code].get(dt, np.nan) if code in fwd_ret.columns else np.nan)

        X_day = np.array(row_list)   # (n_codes, n_feats)
        # 过滤含NaN的行
        valid_mask = ~np.isnan(X_day).any(axis=1)
        if valid_mask.sum() < 10:
            continue

        gp_vals = gp_miner.transform(X_day[valid_mask])  # (n_valid, n_gp)
        ret_arr = np.array(ret_list)

        for g in range(n_gp):
            day_fv = np.full(len(valid_codes), np.nan)
            day_fv[valid_mask] = gp_vals[:, g]
            fv[g].append(day_fv)
        fr.append(ret_arr)

    if not fr:
        return []

    fr_mat = np.array(fr)   # (n_dates, n_codes)
    formulas = gp_miner.factor_formulas()

    candidates = []
    for g in range(n_gp):
        fv_mat = np.array(fv[g])   # (n_dates, n_codes)
        stats = eval_factor_ic(fv_mat, fr_mat)
        expr = formulas[g].split(": ", 1)[1] if ": " in formulas[g] else formulas[g]
        candidates.append({
            "expression":  expr,
            "ic_mean":     stats["ic_mean"],
            "ic_std":      stats["ic_std"],
            "icir":        stats["icir"],
            "win_rate":    stats["win_rate"],
            "train_label": train_label,
            "forward_days": forward_days,
            "n_train_dates": len(fr),
        })
        print(f"    [因子{g+1}] IC={stats['ic_mean']:+.4f}  ICIR={stats['icir']:+.4f}  "
              f"胜率={stats['win_rate']:.3f}  {expr[:60]}")

    return candidates


def run(args):
    print("=" * 62)
    print("  GP 量价因子挖掘 + 因子入库 + 日频调仓回测")
    print("=" * 62)
    print(f"  回测区间       : {args.start} ~ {args.end or '最新'}")
    print(f"  训练窗口       : {args.train_window} 天")
    print(f"  GP重训间隔     : {args.retrain_interval} 天")
    print(f"  预测期         : {args.forward_days} 日")
    print(f"  GP因子数       : {args.n_components}")
    print(f"  遗传代数       : {args.generations}")
    print(f"  种群大小       : {args.population_size}")
    print(f"  选股数量       : Top {args.topn}")
    print(f"  入库IC阈值     : |IC| > {args.ic_threshold}")
    print(f"  入库ICIR阈值   : |ICIR| > {args.icir_threshold}")
    print("=" * 62)

    t0 = time.time()
    print("\n[1/4] 加载行情数据...")
    price_df = load_index_price(start=args.start, end=args.end)
    n_codes  = price_df.index.get_level_values("code").nunique()

    close_wide  = price_df["close"].unstack("code").sort_index()
    high_wide   = price_df["high"].unstack("code").sort_index()
    low_wide    = price_df["low"].unstack("code").sort_index()
    open_wide   = price_df["open"].unstack("code").sort_index()
    volume_wide = price_df["volume"].unstack("code").sort_index()
    amount_wide = price_df["amount"].unstack("code").sort_index()
    all_dates   = close_wide.index
    print(f"      {n_codes} 个标的，{len(all_dates)} 个交易日  ({time.time()-t0:.1f}s)")

    print("\n[2/4] 预计算量价特征...")
    t1 = time.time()
    feat_dict = {}
    for code in close_wide.columns:
        tmp = pd.DataFrame({
            "open": open_wide[code], "high": high_wide[code],
            "low":  low_wide[code],  "close": close_wide[code],
            "volume": volume_wide[code], "amount": amount_wide[code],
        }).dropna()
        if len(tmp) < args.train_window + 10:
            continue
        feat_dict[code] = build_raw_features(tmp)

    valid_codes = list(feat_dict.keys())
    feat_names  = list(feat_dict[valid_codes[0]].columns)
    print(f"      有效标的 {len(valid_codes)} 个，特征维度 {len(feat_names)}  ({time.time()-t1:.1f}s)")

    print("\n[3/4] 滚动 GP 训练 + 因子评估入库 + 日频调仓...")
    t2 = time.time()

    fwd_rank  = build_target(close_wide, forward=args.forward_days)
    daily_port_ret  = []
    daily_bench_ret = []
    daily_selection = []
    gp_miner        = None
    last_train_idx  = -9999
    total_added     = 0

    start_i = args.train_window

    for i, dt in enumerate(all_dates):
        if i < start_i:
            continue

        need_retrain = (i - last_train_idx) >= args.retrain_interval

        if need_retrain:
            train_dates = all_dates[max(0, i - args.train_window): i]

            X_list, y_list = [], []
            for code in valid_codes:
                feat_df = feat_dict[code]
                common  = feat_df.index.intersection(train_dates)
                if len(common) < 30:
                    continue
                X_sub = feat_df.loc[common].values
                y_sub = fwd_rank[code].reindex(common).values if code in fwd_rank.columns else np.full(len(common), np.nan)
                mask  = ~(np.isnan(X_sub).any(axis=1) | np.isnan(y_sub))
                if mask.sum() < 20:
                    continue
                X_list.append(X_sub[mask])
                y_list.append(y_sub[mask])

            if X_list:
                X_train = np.vstack(X_list)
                y_train = np.concatenate(y_list)

                print(f"\n  ── [{dt.date()}] GP训练 "
                      f"样本{len(X_train):,} | 特征{X_train.shape[1]} ──")
                t_gp = time.time()
                gp_miner = GPFactorMiner(
                    n_components    = args.n_components,
                    generations     = args.generations,
                    population_size = args.population_size,
                    forward_days    = args.forward_days,
                    random_state    = 42,
                )
                gp_miner.fit(X_train, y_train, feature_names=feat_names)
                last_train_idx = i
                print(f"  GP耗时 {time.time()-t_gp:.1f}s，评估因子IC...")

                # ── 评估 + 入库 ──────────────────────────────
                candidates = evaluate_and_save_factors(
                    gp_miner, feat_dict, train_dates,
                    close_wide, args.forward_days,
                    train_label=str(dt.date()),
                )
                _, added = add_factors(
                    candidates,
                    ic_threshold   = args.ic_threshold,
                    icir_threshold = args.icir_threshold,
                )
                total_added += len(added)
                if added:
                    print(f"  [OK] 本轮入库 {len(added)} 个因子（累计 {total_added} 个）")
                else:
                    print(f"  [--] 本轮无因子达标")

        if gp_miner is None:
            continue

        # 日频截面推理
        scores = {}
        for code in valid_codes:
            feat_df = feat_dict[code]
            if dt not in feat_df.index:
                continue
            row = feat_df.loc[dt].values
            if np.isnan(row).any():
                continue
            gp_vals = gp_miner.transform(row.reshape(1, -1))[0]
            if np.isnan(gp_vals).any() or np.isinf(gp_vals).any():
                continue
            scores[code] = float(np.nanmean(gp_vals))

        if len(scores) < args.topn * 2:
            continue

        score_z  = cs_zscore(pd.Series(scores))
        selected = score_z.nlargest(args.topn).index.tolist()

        if i + 1 >= len(all_dates):
            continue
        next_dt     = all_dates[i + 1]
        daily_ret_w = close_wide.pct_change().loc[next_dt]
        port_r      = daily_ret_w[selected].mean()
        bench_r     = daily_ret_w[valid_codes].mean()
        if pd.isna(port_r) or pd.isna(bench_r):
            continue

        daily_port_ret.append({"timetag": next_dt, "port_ret": port_r})
        daily_bench_ret.append({"timetag": next_dt, "bench_ret": bench_r})
        for rank_i, code in enumerate(selected, 1):
            daily_selection.append({
                "timetag": next_dt, "code": code,
                "score": float(score_z[code]), "rank": rank_i, "selected": True,
            })

        if i % 50 == 0:
            print(f"  [{dt.date()}] 已推理 {i-start_i+1} 天  ({time.time()-t2:.0f}s)")

    print(f"\n  推理完成，共 {len(daily_port_ret)} 个交易日  ({time.time()-t2:.1f}s)")

    # ── 4. 绩效 + 报告 ─────────────────────────────────────
    print("\n[4/4] 绩效统计与报告...")
    if not daily_port_ret:
        print("  无有效回测数据。")
        return

    port_df = pd.DataFrame(daily_port_ret).set_index("timetag")
    port_df["bench_ret"] = pd.DataFrame(daily_bench_ret).set_index("timetag")["bench_ret"]
    port_df = port_df.dropna()

    metrics      = calc_metrics(port_df)
    selection_df = pd.DataFrame(daily_selection)

    print("\n" + "─" * 50)
    print("  绩效摘要（GP量价因子，日频调仓）")
    print("─" * 50)
    print(f"  组合年化收益  : {metrics['ann_return_port']*100:+.2f}%")
    print(f"  基准年化收益  : {metrics['ann_return_bench']*100:+.2f}%")
    print(f"  年化超额收益  : {(metrics['ann_return_port']-metrics['ann_return_bench'])*100:+.2f}%")
    print(f"  夏普比率      : {metrics['sharpe_port']:.3f}")
    print(f"  最大回撤      : {metrics['max_drawdown_port']*100:.2f}%")
    print(f"  卡玛比率      : {metrics['calmar_port']:.3f}")
    print(f"  日胜率        : {metrics['win_rate_daily']*100:.1f}%")
    print("─" * 50)

    # 因子库摘要
    print_library_summary()

    if len(selection_df):
        latest_date = selection_df["timetag"].max()
        latest = selection_df[
            (selection_df["timetag"] == latest_date) & selection_df["selected"]
        ][["code", "score", "rank"]].sort_values("rank")
        print(f"\n  最新选股（{pd.Timestamp(latest_date).strftime('%Y-%m-%d')}）:")
        print(latest.to_string(index=False))

    output = os.path.join(os.path.dirname(__file__), args.output)
    config = dict(
        start=args.start,
        end=args.end or str(all_dates[-1].date()),
        rebalance_freq="日频调仓",
        topn=args.topn,
        n_codes=len(valid_codes),
        n_factors=f"{args.n_components} GP因子",
    )
    generate_report(metrics, selection_df,
                    price_df[[]].reset_index().set_index(["code","timetag"]).reindex(columns=[]),
                    config, output)
    print(f"\n  总耗时：{time.time()-t0:.1f}s")
    print(f"  因子库路径：{os.path.abspath('factor_library.json')}")
    print("=" * 62)


def parse_args():
    p = argparse.ArgumentParser()
    p.add_argument("--start",            default="2020-01-01")
    p.add_argument("--end",              default=None)
    p.add_argument("--train_window",     default=240, type=int)
    p.add_argument("--retrain_interval", default=60,  type=int)
    p.add_argument("--forward_days",     default=5,   type=int)
    p.add_argument("--n_components",     default=8,   type=int)
    p.add_argument("--generations",      default=20,  type=int)
    p.add_argument("--population_size",  default=1000,type=int)
    p.add_argument("--topn",             default=10,  type=int)
    p.add_argument("--ic_threshold",     default=0.02, type=float)
    p.add_argument("--icir_threshold",   default=0.3,  type=float)
    p.add_argument("--output",           default="report_gp.html")
    return p.parse_args()


if __name__ == "__main__":
    run(parse_args())
