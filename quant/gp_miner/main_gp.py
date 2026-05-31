"""
日频调仓回测主程序（gplearn 量价因子版）

流程：
  ┌─────────────────────────────────────────────────┐
  │  滚动训练窗口 (train_window 天)                   │
  │    → 构造量价特征 X                               │
  │    → 目标 y = 截面未来N日收益排名                  │
  │    → gplearn 挖掘因子表达式                       │
  │  ──────────────────────────────────────────────  │
  │  每日截面推理窗口 (inference_window 天)            │
  │    → 用挖掘的表达式计算当日各标的因子值             │
  │    → 截面标准化 → 合成得分 → 选 Top-N             │
  │    → 持有到次日，计算收益                          │
  └─────────────────────────────────────────────────┘

  每隔 retrain_interval 天重新训练一次 GP。
"""

import os, sys, time, warnings, argparse
import numpy as np
import pandas as pd
warnings.filterwarnings("ignore")

# quant/ 根目录加入路径，使 core/ gp_miner/ 子包可直接 import
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
from core.db       import load_index_price
from gp_miner.gp_miner import GPFactorMiner, build_raw_features, build_target
from core.backtest import calc_metrics
from core.report   import generate_report

# ── 截面标准化 ─────────────────────────────────────────────────
def cs_zscore(s: pd.Series) -> pd.Series:
    mu, std = s.mean(), s.std()
    return (s - mu) / (std + 1e-8) if std > 1e-8 else s * 0


# ── 主流程 ─────────────────────────────────────────────────────
def run(args):
    print("=" * 58)
    print("  GP 量价因子挖掘 + 日频调仓回测")
    print("=" * 58)
    print(f"  回测区间       : {args.start} ~ {args.end or '最新'}")
    print(f"  训练窗口       : {args.train_window} 天")
    print(f"  GP重训间隔     : {args.retrain_interval} 天")
    print(f"  预测期         : {args.forward_days} 日")
    print(f"  GP因子数       : {args.n_components}")
    print(f"  遗传代数       : {args.generations}")
    print(f"  种群大小       : {args.population_size}")
    print(f"  选股数量       : Top {args.topn}")
    print("=" * 58)

    # ── 1. 加载数据 ───────────────────────────────────────────
    t0 = time.time()
    print("\n[1/4] 加载行情数据...")
    price_df = load_index_price(start=args.start, end=args.end)
    n_codes  = price_df.index.get_level_values("code").nunique()

    # 转成宽表，方便截面操作
    close_wide  = price_df["close"].unstack("code").sort_index()
    high_wide   = price_df["high"].unstack("code").sort_index()
    low_wide    = price_df["low"].unstack("code").sort_index()
    open_wide   = price_df["open"].unstack("code").sort_index()
    volume_wide = price_df["volume"].unstack("code").sort_index()
    amount_wide = price_df["amount"].unstack("code").sort_index()

    all_dates = close_wide.index
    codes     = close_wide.columns.tolist()
    print(f"      {n_codes} 个标的，{len(all_dates)} 个交易日  ({time.time()-t0:.1f}s)")

    # ── 2. 预计算每只标的的原始特征（避免重复计算） ────────────
    print("\n[2/4] 预计算量价特征...")
    t1 = time.time()
    feat_dict = {}   # code -> DataFrame(timetag, features)
    for code in codes:
        tmp = pd.DataFrame({
            "open":   open_wide[code],
            "high":   high_wide[code],
            "low":    low_wide[code],
            "close":  close_wide[code],
            "volume": volume_wide[code],
            "amount": amount_wide[code],
        }).dropna()
        if len(tmp) < args.train_window + 10:
            continue
        feat_dict[code] = build_raw_features(tmp)

    valid_codes = list(feat_dict.keys())
    feat_names  = list(feat_dict[valid_codes[0]].columns)
    n_feats     = len(feat_names)
    print(f"      有效标的 {len(valid_codes)} 个，特征维度 {n_feats}  ({time.time()-t1:.1f}s)")
    print(f"      特征列表：{feat_names}")

    # ── 3. 滚动训练 + 日频调仓 ───────────────────────────────
    print("\n[3/4] 滚动 GP 训练 + 日频调仓...")
    t2 = time.time()

    # 目标变量（截面未来收益排名）
    fwd_rank = build_target(close_wide, forward=args.forward_days)

    daily_port_ret  = []   # 每日组合收益
    daily_bench_ret = []   # 每日基准收益
    daily_selection = []   # 选股记录
    gp_miner        = None
    last_train_idx  = -9999

    # 从 train_window 之后开始
    start_i = args.train_window

    for i, dt in enumerate(all_dates):
        if i < start_i:
            continue

        # 是否需要重新训练 GP
        need_retrain = (i - last_train_idx) >= args.retrain_interval

        if need_retrain:
            train_dates = all_dates[max(0, i - args.train_window): i]

            # 构造训练样本：所有标的 × 训练日期
            X_list, y_list = [], []
            for code in valid_codes:
                feat_df = feat_dict[code]
                common  = feat_df.index.intersection(train_dates)
                if len(common) < 30:
                    continue
                X_sub = feat_df.loc[common].values
                y_sub = fwd_rank[code].reindex(common).values
                mask  = ~(np.isnan(X_sub).any(axis=1) | np.isnan(y_sub))
                if mask.sum() < 20:
                    continue
                X_list.append(X_sub[mask])
                y_list.append(y_sub[mask])

            if X_list:
                X_train = np.vstack(X_list)
                y_train = np.concatenate(y_list)

                print(f"  [{dt.date()}] 重新训练 GP："
                      f" 样本 {len(X_train):,}，特征 {X_train.shape[1]} ...")
                t_gp = time.time()
                gp_miner = GPFactorMiner(
                    n_components   = args.n_components,
                    generations    = args.generations,
                    population_size= args.population_size,
                    forward_days   = args.forward_days,
                    random_state   = 42,
                )
                gp_miner.fit(X_train, y_train, feature_names=feat_names)
                last_train_idx = i

                # 打印挖掘到的因子表达式
                for formula in gp_miner.factor_formulas():
                    print(f"    {formula}")
                print(f"    GP训练耗时 {time.time()-t_gp:.1f}s")

        if gp_miner is None:
            continue

        # ── 当日截面推理：计算各标的 GP 因子值 ──────────────
        # 用过去 inference_window 天的特征做输入
        infer_dates = all_dates[max(0, i - args.train_window): i + 1]

        scores = {}
        for code in valid_codes:
            feat_df = feat_dict[code]
            if dt not in feat_df.index:
                continue
            # 取当日特征行
            row = feat_df.loc[dt].values
            if np.isnan(row).any():
                continue
            # 变换得到 GP 因子值
            gp_vals = gp_miner.transform(row.reshape(1, -1))[0]
            if np.isnan(gp_vals).any() or np.isinf(gp_vals).any():
                continue
            # 截面合成得分（等权）
            scores[code] = float(np.nanmean(gp_vals))

        if len(scores) < args.topn * 2:
            continue

        score_series = pd.Series(scores)
        # 截面 z-score
        score_z = cs_zscore(score_series)
        # 选 Top-N
        selected = score_z.nlargest(args.topn).index.tolist()

        # ── 计算次日收益（T+1 持有）──────────────────────────
        if i + 1 >= len(all_dates):
            continue
        next_dt = all_dates[i + 1]

        daily_ret_wide = close_wide.pct_change().loc[next_dt]
        port_r  = daily_ret_wide[selected].mean()
        bench_r = daily_ret_wide[valid_codes].mean()

        if pd.isna(port_r) or pd.isna(bench_r):
            continue

        daily_port_ret.append({"timetag": next_dt, "port_ret": port_r})
        daily_bench_ret.append({"timetag": next_dt, "bench_ret": bench_r})

        # 记录选股
        for rank_i, code in enumerate(selected, 1):
            daily_selection.append({
                "timetag":  next_dt,
                "code":     code,
                "score":    float(score_z[code]),
                "rank":     rank_i,
                "selected": True,
            })

        if i % 50 == 0:
            elapsed = time.time() - t2
            print(f"  [{dt.date()}] 已处理 {i-start_i+1} 天，选股：{selected[:5]}...  ({elapsed:.0f}s)")

    print(f"\n  日频推理完成，共 {len(daily_port_ret)} 个交易日  ({time.time()-t2:.1f}s)")

    # ── 4. 绩效统计 + 报告 ───────────────────────────────────
    print("\n[4/4] 绩效统计与报告生成...")
    if not daily_port_ret:
        print("  无有效回测数据，请检查参数。")
        return

    port_df = pd.DataFrame(daily_port_ret).set_index("timetag")
    port_df["bench_ret"] = pd.DataFrame(daily_bench_ret).set_index("timetag")["bench_ret"]
    port_df = port_df.dropna()

    metrics = calc_metrics(port_df)
    selection_df = pd.DataFrame(daily_selection)

    print("\n" + "─" * 48)
    print("  绩效摘要（GP量价因子，日频调仓）")
    print("─" * 48)
    print(f"  组合年化收益  : {metrics['ann_return_port']*100:+.2f}%")
    print(f"  基准年化收益  : {metrics['ann_return_bench']*100:+.2f}%")
    print(f"  年化超额收益  : {(metrics['ann_return_port']-metrics['ann_return_bench'])*100:+.2f}%")
    print(f"  夏普比率      : {metrics['sharpe_port']:.3f}")
    print(f"  最大回撤      : {metrics['max_drawdown_port']*100:.2f}%")
    print(f"  卡玛比率      : {metrics['calmar_port']:.3f}")
    print(f"  日胜率        : {metrics['win_rate_daily']*100:.1f}%")
    print("─" * 48)

    # 最新选股
    if len(selection_df):
        latest_date = selection_df["timetag"].max()
        latest = selection_df[
            (selection_df["timetag"] == latest_date) & selection_df["selected"]
        ][["code", "score", "rank"]].sort_values("rank")
        print(f"\n  最新选股（{pd.Timestamp(latest_date).strftime('%Y-%m-%d')}）:")
        print(latest.to_string(index=False))

    # 生成 HTML 报告
    # 构造一个兼容 report.py 的 factor_df（用 GP 因子值填充）
    dummy_factor = pd.DataFrame(
        index=pd.MultiIndex.from_tuples(
            [(c, d) for d, c in port_df.index.map(lambda x: (x, "000001"))],
            names=["code","timetag"]
        )
    )

    output = os.path.join(os.path.dirname(__file__), args.output)
    config = dict(
        start=args.start,
        end=args.end or str(all_dates[-1].date()),
        rebalance_freq="日频（每日调仓）",
        topn=args.topn,
        n_codes=len(valid_codes),
        n_factors=f"{args.n_components} GP因子",
    )
    generate_report(metrics, selection_df, price_df[[]].reset_index().set_index(["code","timetag"]).reindex(columns=[]),
                    config, output)
    print(f"\n  总耗时：{time.time()-t0:.1f}s")
    print("=" * 58)


def parse_args():
    p = argparse.ArgumentParser(description="GP量价因子挖掘 + 日频调仓回测")
    p.add_argument("--start",            default="2022-01-01")
    p.add_argument("--end",              default=None)
    p.add_argument("--train_window",     default=240, type=int,  help="训练窗口（交易日）")
    p.add_argument("--retrain_interval", default=60,  type=int,  help="GP重新训练间隔（交易日）")
    p.add_argument("--forward_days",     default=5,   type=int,  help="预测期（交易日）")
    p.add_argument("--n_components",     default=5,   type=int,  help="保留GP因子数")
    p.add_argument("--generations",      default=10,  type=int,  help="遗传代数")
    p.add_argument("--population_size",  default=500, type=int,  help="种群大小")
    p.add_argument("--topn",             default=10,  type=int,  help="选股数量")
    p.add_argument("--output",           default="report_gp.html")
    return p.parse_args()


if __name__ == "__main__":
    run(parse_args())
