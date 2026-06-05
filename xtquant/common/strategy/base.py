# -*- coding: utf-8 -*-
"""
策略基类：定义策略接口
"""
import logging

logger = logging.getLogger(__name__)


class BaseStrategy:
    """
    策略基类

    子类需实现 on_bar() 方法。
    """

    def __init__(self, config):
        self._config = config
        self._trader = None
        self._name = config.STRATEGY_NAME

    def set_trader(self, trader):
        """注入 trader 实例，供下单使用"""
        self._trader = trader

    def set_managers(self, order_mgr=None, position_mgr=None, asset_mgr=None):
        """注入状态管理器实例"""
        self._order_mgr = order_mgr
        self._position_mgr = position_mgr
        self._asset_mgr = asset_mgr

    def prepare(self):
        """
        启动前的准备工作（可选覆盖）

        策略可在此方法中加载历史数据、初始化状态等。
        在订阅实时行情之前调用。
        """
        pass

    def on_day_start(self, date_str):
        """
        每个交易日开盘时调用

        策略在此刷新持仓/资金、重置日内计数器等。
        :param date_str: YYYYMMDD
        """
        pass

    def on_bar(self, stock_code, bar):
        """
        收到新 K 线回调
        :param stock_code: 股票代码 e.g. "510500.SH"
        :param bar: dict, 包含 time, open, high, low, close, volume, amount
        """
        raise NotImplementedError

    @property
    def name(self):
        return self._name

    @property
    def trader(self):
        return self._trader
