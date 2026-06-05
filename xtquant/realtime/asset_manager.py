# -*- coding: utf-8 -*-
"""
资金/资产管理：通过 TradingCallback 事件维护账户资产的实时状态。
"""
import logging
from threading import Lock

logger = logging.getLogger(__name__)


class AssetManager:
    """
    资产（资金）管理器

    监听 callback 的 asset 事件（资产推送），
    维护最新的账户资产快照。
    """

    def __init__(self, callback):
        self._lock = Lock()
        # XtAsset 对象
        self._asset = None

        # 注册事件监听
        callback.register_listener("asset", self._on_asset)

    # ---- 事件处理 ----

    def _on_asset(self, asset):
        """资产推送"""
        with self._lock:
            self._asset = asset
            logger.debug(
                f"[AssetMgr] 资产更新: 总资产={asset.total_asset:.2f}, "
                f"可用={asset.cash:.2f}, 市值={asset.market_value:.2f}, "
                f"冻结={asset.frozen_cash:.2f}"
            )

    # ---- 查询接口 ----

    def get_asset(self):
        """获取最新资产快照（XtAsset 对象）"""
        with self._lock:
            return self._asset

    def get_total_asset(self):
        """总资产 = 可用资金 + 冻结资金 + 持仓市值"""
        a = self.get_asset()
        return a.total_asset if a else 0.0

    def get_cash(self):
        """可用资金"""
        a = self.get_asset()
        return a.cash if a else 0.0

    def get_frozen_cash(self):
        """冻结资金（挂单占用）"""
        a = self.get_asset()
        return a.frozen_cash if a else 0.0

    def get_market_value(self):
        """持仓市值"""
        a = self.get_asset()
        return a.market_value if a else 0.0

    def get_available_buying_power(self, multiplier=1.0):
        """
        估算可买金额（考虑持仓市值和可用资金）
        :param multiplier: 杠杆倍数，普通账户为 1.0
        """
        return self.get_cash() * multiplier

    def refresh(self, trader):
        """
        主动从 QMT 同步一次资产数据。
        在策略启动时调用，确保初始数据准确。
        """
        asset = trader.query_asset()
        if asset is None:
            logger.warning("[AssetMgr] 同步资产失败（query_asset 返回空）")
            return
        with self._lock:
            self._asset = asset
        logger.info(
            f"[AssetMgr] 同步资产: 总资产={asset.total_asset:.2f}, "
            f"可用={asset.cash:.2f}"
        )
