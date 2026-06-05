# -*- coding: utf-8 -*-
"""
持仓状态管理：通过 TradingCallback 事件维护持仓的实时状态。
"""
import logging
from threading import Lock

logger = logging.getLogger(__name__)


class PositionManager:
    """
    持仓管理器

    监听 callback 的 position 事件（持仓推送），
    维护内存中的持仓字典，策略可直接查询。
    """

    def __init__(self, callback):
        self._lock = Lock()
        # {stock_code: XtPosition}
        self._positions = {}

        # 注册事件监听
        callback.register_listener("position", self._on_position)

    # ---- 事件处理 ----

    def _on_position(self, position):
        """持仓推送"""
        with self._lock:
            self._positions[position.stock_code] = position
            logger.debug(
                f"[PosMgr] 持仓更新: {position.stock_code}, "
                f"总量={position.volume}, 可用={position.can_use_volume}, "
                f"市值={position.market_value:.2f}"
            )

    # ---- 查询接口 ----

    def get_position(self, stock_code):
        """
        查询个股持仓
        :return: XtPosition 对象，若无持仓返回 None
        """
        with self._lock:
            return self._positions.get(stock_code)

    def get_position_qty(self, stock_code):
        """查询个股持仓总量（股）"""
        pos = self.get_position(stock_code)
        return pos.volume if pos else 0

    def get_can_use_qty(self, stock_code):
        """查询个股可用数量（股），即可卖出数量"""
        pos = self.get_position(stock_code)
        return pos.can_use_volume if pos else 0

    def get_position_value(self, stock_code):
        """查询个股持仓市值"""
        pos = self.get_position(stock_code)
        return pos.market_value if pos else 0.0

    def get_all_positions(self):
        """查询所有持仓"""
        with self._lock:
            return list(self._positions.values())

    def get_stock_codes(self):
        """查询持有股票的代码列表"""
        with self._lock:
            return list(self._positions.keys())

    def has_position(self, stock_code):
        """是否持有某股票"""
        return self.get_position_qty(stock_code) > 0

    def get_total_market_value(self):
        """计算所有持仓的总市值"""
        with self._lock:
            return sum(p.market_value for p in self._positions.values())

    def refresh(self, trader):
        """
        主动从 QMT 同步一次完整持仓列表。
        在策略启动时调用，确保初始数据准确。
        """
        positions = trader.query_positions()
        if positions is None:
            logger.warning("[PosMgr] 同步持仓失败（query_positions 返回空）")
            return
        with self._lock:
            self._positions.clear()
            for p in positions:
                self._positions[p.stock_code] = p
        logger.info(f"[PosMgr] 同步持仓完成: {len(positions)} 只股票")
