# -*- coding: utf-8 -*-
"""
回测入口：加载历史数据，运行回测引擎，输出结果。
"""
import logging
import sys
import os
from datetime import datetime

# 确保能找到项目根目录（backtest/ 的上级为项目根目录）
_project_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, _project_root)

from common import config
from common.strategy.demo import IntradayReverseTStrategy
from backtest.engine import BacktestEngine


def setup_logging():
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(message)s",
        datefmt="%H:%M:%S",
        handlers=[logging.StreamHandler(sys.stdout)],
    )


def main():
    setup_logging()
    logger = logging.getLogger(__name__)

    # 创建带时间戳的输出目录
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    output_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), timestamp)
    os.makedirs(output_dir, exist_ok=True)
    logger.info(f"输出目录: {output_dir}")

    logger.info("=" * 60)
    logger.info("QMT 策略回测")
    logger.info(f"标的: {config.STOCK_POOL}")
    logger.info(f"初始资金: 1,000,000")
    logger.info("=" * 60)

    # 创建引擎
    engine = BacktestEngine(
        config=config,
        strategy_class=IntradayReverseTStrategy,
        initial_cash=1_000_000,
    )

    # 加载数据（使用项目根目录下的 data/，只加载 1m）
    data_dir = os.path.join(_project_root, "data")
    engine.load_csv_data(data_dir, period="1m")

    # 运行回测（前 60 根 bar 预热 SMA）
    engine.run(warmup_bars=60)

    # 输出结果到带时间戳的子目录
    engine.print_summary()
    engine.export_trades_csv(os.path.join(output_dir, "trades.csv"))
    engine.export_daily_csv(os.path.join(output_dir, "daily.csv"))

    logger.info(f"回测完成，结果已保存到 {output_dir}")


if __name__ == "__main__":
    main()
