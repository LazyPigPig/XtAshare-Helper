# -*- coding: utf-8 -*-
"""
入口：组装各模块，启动策略运行
"""
import logging
import sys
import os

# 确保能找到项目根目录（realtime/ 的上级为项目根目录）
_project_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, _project_root)

from common import config
from realtime.callback import TradingCallback
from realtime.trader import Trader
from realtime.market import MarketDataProducer
from common.strategy.demo import IntradayReverseTStrategy
from realtime.order_manager import OrderManager
from realtime.position_manager import PositionManager
from realtime.asset_manager import AssetManager


def setup_logging():
    """配置日志"""
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(message)s",
        datefmt="%H:%M:%S",
        handlers=[
            logging.StreamHandler(sys.stdout),
            logging.FileHandler("qmt_strategy.log", encoding="utf-8"),
        ],
    )


def main():
    setup_logging()
    logger = logging.getLogger(__name__)
    logger.info("=" * 50)
    logger.info("QMT 策略启动")
    logger.info(f"账号: {config.ACCOUNT_ID}")
    logger.info(f"标的: {config.STOCK_POOL}")
    logger.info("=" * 50)

    # 1. 交易回调
    callback = TradingCallback()

    # 2. 状态管理器（自动监听 callback 事件维护内存状态）
    order_mgr = OrderManager(callback)
    position_mgr = PositionManager(callback)
    asset_mgr = AssetManager(callback)

    # 3. 交易执行层
    trader = Trader(config, callback)
    if not trader.start():
        logger.error("交易模块启动失败，退出")
        return

    # 4. 策略（注入 trader + 管理器 → 预热）
    strategy = IntradayReverseTStrategy(config)
    strategy.set_trader(trader)
    strategy.set_managers(
        order_mgr=order_mgr,
        position_mgr=position_mgr,
        asset_mgr=asset_mgr,
    )
    strategy.prepare()

    # 5. 行情生产层
    market = MarketDataProducer(
        strategy,
        stock_list=config.STOCK_POOL,
        period=config.DATA_PERIOD,
    )
    market.subscribe()

    logger.info("策略已启动，等待行情驱动 ...")

    try:
        # 阻塞，等待行情回调
        market.run_forever()
    except KeyboardInterrupt:
        logger.info("收到中断信号，正在停止 ...")
    finally:
        market.unsubscribe()
        trader.stop()
        logger.info("策略已停止")


if __name__ == "__main__":
    main()
