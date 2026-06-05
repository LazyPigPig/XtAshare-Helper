# -*- coding: utf-8 -*-
"""
交易执行层：封装 XtQuantTrader，仅负责交易操作（下单/撤单/查询）。
不涉及任何行情订阅。
"""
import logging

from xtquant.xttrader import XtQuantTrader
from xtquant.xttype import StockAccount
from xtquant import xtconstant

logger = logging.getLogger(__name__)


class Trader:
    """
    QMT 交易接口封装
    """

    def __init__(self, config, callback):
        """
        :param config: 配置模块
        :param callback: XtQuantTraderCallback 实例
        """
        self._account = StockAccount(config.ACCOUNT_ID, config.ACCOUNT_TYPE)
        self._trader = XtQuantTrader(config.QMT_PATH, config.SESSION_ID, callback)
        self._config = config

    def start(self):
        """启动并连接 QMT，订阅账号推送"""
        logger.info("[Trader] 启动中 ...")
        self._trader.start()
        connect_result = self._trader.connect()
        if connect_result != 0:
            logger.error(f"[Trader] 连接 QMT 失败, 返回值={connect_result}")
            return False
        logger.info("[Trader] 连接 QMT 成功")

        # 订阅账号推送
        subscribe_result = self._trader.subscribe(self._account)
        if subscribe_result != 0:
            logger.error(f"[Trader] 订阅账号推送失败, 返回值={subscribe_result}")
            return False
        logger.info("[Trader] 订阅账号推送成功")
        return True

    def stop(self):
        """停止交易模块"""
        logger.info("[Trader] 停止中 ...")
        self._trader.stop()

    # ---- 下单接口 ----

    def buy(self, stock_code, price, volume, price_type=None):
        """
        买入（同步）
        :param stock_code: e.g. "510500.SH"
        :param price: 价格（限价单时有效，市价单填 0）
        :param volume: 数量（股）
        :param price_type: 报价类型，默认限价单 FIX_PRICE
        :return: order_id, -1 表示失败
        """
        if price_type is None:
            price_type = xtconstant.LATEST_PRICE
        order_id = self._trader.order_stock(
            self._account,
            stock_code,
            xtconstant.STOCK_BUY,
            volume,
            price_type,
            price,
            strategy_name=self._config.STRATEGY_NAME
        )
        logger.info(f"[Trader] 买入 {stock_code} {volume}股 @ {price}, 单号={order_id}")
        return order_id

    def buy_market(self, stock_code, volume):
        """
        市价买入
        """
        return self.buy(stock_code, 0, volume, price_type=xtconstant.LATEST_PRICE)

    def sell(self, stock_code, price, volume, price_type=None):
        """
        卖出（同步）
        :param stock_code: e.g. "510500.SH"
        :param price: 价格
        :param volume: 数量（股）
        :param price_type: 报价类型，默认 LIMIT_PRICE
        :return: order_id, -1 表示失败
        """
        if price_type is None:
            price_type = xtconstant.LATEST_PRICE
        order_id = self._trader.order_stock(
            self._account,
            stock_code,
            xtconstant.STOCK_SELL,
            volume,
            price_type,
            price,
            strategy_name=self._config.STRATEGY_NAME
        )
        logger.info(f"[Trader] 卖出 {stock_code} {volume}股 @ {price}, 单号={order_id}")
        return order_id

    def sell_market(self, stock_code, volume):
        """
        市价卖出
        """
        return self.sell(stock_code, 0, volume, price_type=xtconstant.LATEST_PRICE)

    def cancel_order(self, order_id):
        """
        撤单
        :param order_id: 委托编号
        :return: 0 成功, -1 已完成无法撤, -2 未找到, -3 未登录
        """
        result = self._trader.cancel_order_stock(self._account, order_id)
        logger.info(f"[Trader] 撤单 {order_id}, 结果={result}")
        return result

    # ---- 查询接口 ----

    def query_asset(self):
        """查询资产"""
        return self._trader.query_stock_asset(self._account)

    def query_positions(self):
        """查询所有持仓"""
        return self._trader.query_stock_positions(self._account)

    def query_position(self, stock_code):
        """查询单个股票持仓"""
        return self._trader.query_stock_position(self._account, stock_code)

    def query_orders(self, cancelable_only=False):
        """查询当日委托"""
        return self._trader.query_stock_orders(self._account, cancelable_only)

    def query_trades(self):
        """查询当日成交"""
        return self._trader.query_stock_trades(self._account)

    @property
    def account(self):
        return self._account

    @property
    def xt_trader(self):
        return self._trader
