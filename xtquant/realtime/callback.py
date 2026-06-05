# -*- coding: utf-8 -*-
"""
交易回调模块：处理 QMT 交易端的推送事件
"""
import logging

from xtquant.xttrader import XtQuantTraderCallback

logger = logging.getLogger(__name__)


class TradingCallback(XtQuantTraderCallback):
    """
    交易回调：接收并记录 QMT 推送的账户/委托/成交/持仓等事件。
    策略可通过注册回调函数来感知事件。
    """

    def __init__(self):
        super().__init__()
        # 外部事件监听器，格式: {event_name: [callable, ...]}
        self._listeners = {}

    def on_connected(self):
        """连接 QMT 成功"""
        logger.info("[Callback] 已连接 QMT")
        self._emit("connected")

    def on_disconnected(self):
        """连接断开"""
        logger.warning("[Callback] 与 QMT 的连接已断开")
        self._emit("disconnected")

    def on_account_status(self, status):
        """账号状态变动"""
        logger.info(f"[Callback] 账号状态: {status.account_id}, 状态={status.status}")
        self._emit("account_status", status)

    def on_stock_asset(self, asset):
        """资产推送"""
        logger.info(f"[Callback] 资产更新: 总资产={asset.total_asset:.2f}, "
                     f"可用={asset.cash:.2f}, 市值={asset.market_value:.2f}")
        self._emit("asset", asset)

    def on_stock_order(self, order):
        """委托状态推送"""
        logger.info(f"[Callback] 委托推送: {order.stock_code}, 单号={order.order_id}, "
                     f"状态={order.order_status}, 量={order.order_volume}, 价={order.price}")
        self._emit("order", order)

    def on_stock_trade(self, trade):
        """成交推送"""
        logger.info(f"[Callback] 成交推送: {trade.stock_code}, 单号={trade.order_id}, "
                     f"成交价={trade.traded_price}, 量={trade.traded_volume}")
        self._emit("trade", trade)

    def on_stock_position(self, position):
        """持仓推送"""
        logger.info(f"[Callback] 持仓推送: {position.stock_code}, 总量={position.volume}, "
                     f"可用={position.can_use_volume}, 市值={position.market_value:.2f}")
        self._emit("position", position)

    def on_order_error(self, order_error):
        """委托失败"""
        logger.error(f"[Callback] 委托失败: {order_error.order_id}, "
                      f"错误码={order_error.error_id}, 信息={order_error.error_msg}")
        self._emit("order_error", order_error)

    def on_cancel_error(self, cancel_error):
        """撤单失败"""
        logger.error(f"[Callback] 撤单失败: 单号={cancel_error.order_id}, "
                      f"错误码={cancel_error.error_id}, 信息={cancel_error.error_msg}")
        self._emit("cancel_error", cancel_error)

    def on_order_stock_async_response(self, response):
        """异步下单反馈"""
        logger.info(f"[Callback] 异步下单反馈: seq={response.seq}, 单号={response.order_id}, "
                     f"错误={response.error_msg}")
        self._emit("order_async_response", response)

    def on_cancel_order_stock_async_response(self, response):
        """异步撤单反馈"""
        logger.info(f"[Callback] 异步撤单反馈: seq={response.seq}, 单号={response.order_id}")
        self._emit("cancel_async_response", response)

    # ---- 事件监听机制 ----
    def register_listener(self, event: str, callback):
        """注册事件监听器"""
        self._listeners.setdefault(event, []).append(callback)

    def _emit(self, event: str, *args, **kwargs):
        """触发事件"""
        for cb in self._listeners.get(event, []):
            try:
                cb(*args, **kwargs)
            except Exception as e:
                logger.exception(f"[Callback] 事件 {event} 回调异常: {e}")
