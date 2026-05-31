"""
多因子选股主程序
用法：
    py main.py                          # 默认参数运行
    py main.py --start 2020-01-01       # 自定义起始日期
    py main.py --topn 15 --freq ME      # 选15只，月末调仓
    py main.py --freq QE --topn 10      # 季末调仓
"""
import argparse
import os
import sys
import time
import pandas as pd

# 把 quant 目录加入路径，使 core/ 等子包可直接 import
sys.path.insert(0, os.path.dirname(__file__))

from core.db       import load_index_price, load_all_codes
from core.factors  import calc_factors_all_codes
from core.selector import rolling_selection
from core.backtest import build_portfolio_returns, calc_metrics
from core.report   import generate_report


def parse_args():
    parser = argparse.ArgumentParser(description="多因子选股回测")
    parser.add_argument("--start",  default="2020-01-01", help="回测起始日期")
    parser.add_argument("--end",    default=None,          help="回测结束日期（默认最新）")
    parser.add_argument("--topn",   default=10, type=int,  help="每期选股数量")
    parser.add_argument("--freq",   default="ME",          help="调仓频率：ME=月末 QE=季末 W=周")
    parser.add_argument("--output", default="report.html", help="报告输出路径")
    return parser.parse_args()


def main():
    args = parse_args()
    output = args.output
    if not os.path.isabs(output):
        output = os.path.join(os.path.dirname(__file__), output)

    print("=" * 55)
    print("  多因子选股回测系统  (index_price)")
    print("=" * 55)
    print(f"  回测区间  : {args.start} ~ {args.end or '最新'}")
    print(f"  调仓频率  : {args.freq}")
    print(f"  选股数量  : Top {args.topn}")
    print("=" * 55)

    # ── 1. 加载数据 ──────────────────────────────────────────
    t0 = time.time()
    print("\n[1/4] 加载行情数据...")
    price_df = load_index_price(start=args.start, end=args.end)
    n_codes  = price_df.index.get_level_values("code").nunique()
    n_days   = price_df.index.get_level_values("timetag").nunique()
    print(f"      加载完成：{n_codes} 个标的，{n_days} 个交易日，"
          f"共 {len(price_df):,} 条记录  ({time.time()-t0:.1f}s)")

    # ── 2. 计算因子 ──────────────────────────────────────────
    print("\n[2/4] 计算因子...")
    t1 = time.time()
    factor_df = calc_factors_all_codes(price_df)
    n_factors = factor_df.shape[1]
    valid_ratio = factor_df.notna().mean().mean()
    print(f"      因子计算完成：{n_factors} 个因子，有效率 {valid_ratio*100:.1f}%  ({time.time()-t1:.1f}s)")
    print(f"      因子列表：{list(factor_df.columns)}")

    # ── 3. 滚动选股 ──────────────────────────────────────────
    print(f"\n[3/4] 按 {args.freq} 滚动选股（Top {args.topn}）...")
    t2 = time.time()
    selection_df = rolling_selection(factor_df, rebalance_freq=args.freq, topn=args.topn)
    n_rebal = selection_df["timetag"].nunique()
    print(f"      共 {n_rebal} 个调仓日  ({time.time()-t2:.1f}s)")

    # ── 4. 回测 + 绩效 ───────────────────────────────────────
    print("\n[4/4] 回测计算...")
    t3 = time.time()
    port_ret_df = build_portfolio_returns(selection_df, price_df)
    metrics     = calc_metrics(port_ret_df)
    print(f"      回测完成  ({time.time()-t3:.1f}s)")

    # ── 打印核心指标 ─────────────────────────────────────────
    print("\n" + "─" * 45)
    print("  绩效摘要")
    print("─" * 45)
    print(f"  组合年化收益  : {metrics['ann_return_port']*100:+.2f}%")
    print(f"  基准年化收益  : {metrics['ann_return_bench']*100:+.2f}%")
    print(f"  年化超额收益  : {(metrics['ann_return_port']-metrics['ann_return_bench'])*100:+.2f}%")
    print(f"  夏普比率      : {metrics['sharpe_port']:.3f}")
    print(f"  最大回撤      : {metrics['max_drawdown_port']*100:.2f}%")
    print(f"  卡玛比率      : {metrics['calmar_port']:.3f}")
    print(f"  日胜率        : {metrics['win_rate_daily']*100:.1f}%")
    print("─" * 45)

    # 最新选股
    latest_date = selection_df["timetag"].max()
    latest = selection_df[
        (selection_df["timetag"] == latest_date) & selection_df["selected"]
    ][["code", "score", "rank"]].sort_values("rank")
    print(f"\n  最新选股（{pd.Timestamp(latest_date).strftime('%Y-%m-%d')}）Top {args.topn}：")
    print(latest.to_string(index=False))

    # ── 生成报告 ─────────────────────────────────────────────
    config = dict(
        start=args.start, end=args.end or str(price_df.index.get_level_values("timetag").max().date()),
        rebalance_freq=args.freq, topn=args.topn,
        n_codes=n_codes, n_factors=n_factors,
    )
    generate_report(metrics, selection_df, factor_df, config, output)
    print(f"\n  总耗时：{time.time()-t0:.1f}s")
    print("=" * 55)


if __name__ == "__main__":
    main()
