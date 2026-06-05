# -*- coding: utf-8 -*-
"""
委托状态管理：通过 TradingCallback 事件维护订单和成交的实时状态。
"""
import logging
from threading import Lock

logger = logging.getLogger(__name__)


class OrderManager:
    """
    订单管理器

    监听 callback 的 order / trade / order_error / cancel_error 事件，
    维护内存中的委托列表和成交记录。
    """

    def __init__(self, callback):
        self._lock = Lock()
        # 委托: {order_id: XtOrder}
        self._orders = {}
        # 成交: list of XtTrade
        self._trades = []
        # 委托失败: {order_id: XtOrderError}
        self._order_errors = {}
        # 撤单失败: list of XtCancelError
        self._cancel_errors = []

        # 注册事件监听
        callback.register_listener("order", self._on_order)
        callback.register_listener("trade", self._on_trade)
        callback.register_listener("order_error", self._on_order_error)
        callback.register_listener("cancel_error", self._on_cancel_error)
        callback.register_listener("order_async_response", self._on_order_async_response)

    # ---- 事件处理 ----

    def _on_order(self, order):
        """委托状态推送"""
        with self._lock:
            self._orders[order.order_id] = order
            logger.debug(
                f"[OrderMgr] 委托更新: {order.stock_code}, "
                f"单号={order.order_id}, 状态={order.order_status}, "
                f"量={order.order_volume}, 已成={order.traded_volume}"
            )

    def _on_trade(self, trade):
        """成交推送"""
        with self._lock:
            self._trades.append(trade)
            logger.debug(
                f"[OrderMgr] 成交: {trade.stock_code}, "
                f"单号={trade.order_id}, 价={trade.traded_price}, "
                f"量={trade.traded_volume}"
            )

    def _on_order_error(self, error):
        """委托失败"""
        with self._lock:
            self._order_errors[error.order_id] = error
            logger.warning(
                f"[OrderMgr] 委托失败: 单号={error.order_id}, "
                f"错误={error.error_msg}"
            )

    def _on_cancel_error(self, error):
        """撤单失败"""
        with self._lock:
            self._cancel_errors.append(error)
            logger.warning(
                f"[OrderMgr] 撤单失败: 单号={error.order_id}, "
                f"错误={error.error_msg}"
            )

    def _on_order_async_response(self, response):
        """异步下单反馈"""
        logger.debug(
            f"[OrderMgr] 异步下单反馈: seq={response.seq}, "
            f"单号={response.order_id}"
        )

    # ---- 查询接口 ----

    def get_order(self, order_id):
        """查询单个委托"""
        with self._lock:
            return self._orders.get(order_id)

    def get_active_orders(self):
        """获取所有未完结的委托（未全部成交且未撤单）"""
        from xtquant import xtconstant
        active_statuses = {
            xtconstant.ORDER_UNREPORTED,
            xtconstant.ORDER_WAIT_REPORTING,
            xtconstant.ORDER_REPORTED,
            xtconstant.ORDER_REPORTED_CANCEL,
            xtconstant.ORDER_PARTSUCC_CANCEL,
            xtconstant.ORDER_PART_SUCC,
        }
        with self._lock:
            return [
                o for o in self._orders.values()
                if o.order_status in active_statuses
            ]

    def get_orders_by_stock(self, stock_code):
        """查询某只股票的所有当日委托"""
        with self._lock:
            return [o for o in self._orders.values() if o.stock_code == stock_code]

    def get_all_orders(self):
        """获取所有当日委托"""
        with self._lock:
            return list(self._orders.values())

    def get_trades(self, stock_code=None):
        """获取成交记录，可按股票代码过滤"""
        with self._lock:
            if stock_code:
                return [t for t in self._trades if t.stock_code == stock_code]
            return list(self._trades)

    def get_today_trade_volume(self, stock_code):
        """查询某只股票今日累计成交量"""
        with self._lock:
            return sum(
                t.traded_volume for t in self._trades
                if t.stock_code == stock_code
            )

    def get_order_errors(self):
        """获取所有委托失败记录"""
        with self._lock:
            return dict(self._order_errors)
