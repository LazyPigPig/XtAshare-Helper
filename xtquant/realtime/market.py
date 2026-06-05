# -*- coding: utf-8 -*-
"""
行情生产层：使用 xtdata 订阅 1 分钟 K 线，回调推送给策略。
"""
import logging
import time
from datetime import datetime

from xtquant import xtdata

logger = logging.getLogger(__name__)


class MarketDataProducer:
    """
    行情数据生产者

    通过 xtdata.subscribe_quote 订阅实时 K 线，
    收到回调后推送给策略的 on_bar() 方法。
    """

    def __init__(self, strategy, stock_list, period="1m"):
        """
        :param strategy: 策略实例（须有 on_bar 方法）
        :param stock_list: 股票代码列表 e.g. ["510500.SH"]
        :param period: K线周期 "1m", "5m", "1d" 等
        """
        self._strategy = strategy
        self._stock_list = stock_list
        self._period = period
        self._seq = None
        self._running = False

    def subscribe(self):
        """
        订阅行情
        """
        if self._running:
            logger.warning("[Market] 行情已订阅，跳过")
            return

        logger.info(f"[Market] 订阅行情: {self._stock_list}, 周期={self._period}")

        for stock_code in self._stock_list:
            seq = xtdata.subscribe_quote(
                stock_code,
                period=self._period,
                callback=self._on_quote
            )
            logger.info(f"[Market] 订阅 {stock_code}, seq={seq}")
            if self._seq is None:
                self._seq = seq

        self._running = True
        logger.info("[Market] 行情订阅完成")

    def unsubscribe(self):
        """退订行情"""
        if self._seq is not None:
            xtdata.unsubscribe_quote(self._seq)
            logger.info(f"[Market] 退订行情, seq={self._seq}")
        self._running = False

    def run_forever(self):
        """阻塞线程，持续接收行情回调"""
        logger.info("[Market] 进入行情接收循环")
        xtdata.run()

    def _on_quote(self, datas):
        """
        xtdata 行情回调
        datas 格式: {stock_code: [[time, open, high, low, close, volume, amount, ...], ...]}
        """
        try:
            for stock_code, bars in datas.items():
                if not bars:
                    continue
                # bars 的最后一条是最新的 bar
                bar = bars[-1]
                bar_dict = self._parse_bar(bar)
                if bar_dict is not None:
                    self._strategy.on_bar(stock_code, bar_dict)
        except Exception as e:
            logger.exception(f"[Market] 行情回调异常: {e}")

    @staticmethod
    def _parse_bar(bar):
        """
        将原始 bar 数据解析为字典。
        原始格式: [timestamp, open, high, low, close, volume, amount, settle, openInterest]
        """
        if not isinstance(bar, (list, tuple)) or len(bar) < 6:
            return None

        ts = bar[0]        # 毫秒时间戳
        return {
            "time": ts,
            "time_str": datetime.fromtimestamp(ts / 1000).strftime("%H:%M:%S"),
            "open": float(bar[1]),
            "high": float(bar[2]),
            "low": float(bar[3]),
            "close": float(bar[4]),
            "volume": float(bar[5]),
            "amount": float(bar[6]) if len(bar) > 6 else 0.0,
        }
