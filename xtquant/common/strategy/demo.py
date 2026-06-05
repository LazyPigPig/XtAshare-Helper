# -*- coding: utf-8 -*-
"""
日内反T策略（先卖后买，保持满仓）

标的：510500.SH（中证500ETF）
周期：1分钟 K 线

逻辑：
1. 开盘满仓持有 510500.SH
2. 计算 SMA(N) 及价格偏离度
3. 价格偏高（> 阈值）→ 卖出部分
4. 价格偏低（< 阈值）→ 买回部分
5. 收盘前强制买回至满仓
"""
import logging
from datetime import datetime

from .base import BaseStrategy
from common.data_loader import DataLoader

logger = logging.getLogger(__name__)


class IntradayReverseTStrategy(BaseStrategy):
    """
    日内反 T 策略

    先卖后买，利用日内波动获利，收盘保持满仓。
    """

    def __init__(self, config):
        super().__init__(config)
        self.stock_code = config.STOCK_POOL[0]

        # 策略参数
        self.sma_period = config.SMA_PERIOD
        self.sell_threshold = config.SELL_THRESHOLD   # +0.3%
        self.buy_threshold = config.BUY_THRESHOLD     # -0.3%
        self.trade_ratio = config.TRADE_VOLUME_RATIO  # 1/3
        self.close_time = config.CLOSE_TIME            # 14:50

        # 价格缓冲区（用于计算 SMA，跨日累积）
        self._price_buffer = []
        self._sma = None

        # 日内状态（每天开盘重置）
        self._base_volume = 0        # 当日初始满仓股数
        self._sold_today = 0         # 当日累计净卖出（卖出-买入），始终 >= 0
        self._current_date = ""      # 当前交易日 YYYYMMDD，用于检测换日
        self._last_signal = ""

    def prepare(self):
        """启动前加载历史行情，预热价格缓冲区"""
        logger.info(f"[{self.name}] 加载历史行情预热 ...")

        # 先下载最近几天的 1m 数据到本地缓存
        DataLoader.download(self.stock_code, "1m", days_back=5)

        # 从本地缓存读取最近 N 根 bar 的收盘价
        needed = self.sma_period * 3  # 多取一些，保证 SMA 计算稳定
        prices = DataLoader.get_bars(self.stock_code, "1m", count=needed)
        if prices:
            self._price_buffer = prices
            logger.info(
                f"[{self.name}] 预热完成: 加载 {len(prices)} 条历史收盘价, "
                f"最新价={prices[-1]:.3f}, SMA({self.sma_period}) 现就可计算"
            )
        else:
            logger.warning(f"[{self.name}] 未获取到历史行情，将等实时数据积累")

    def on_day_start(self, date_str):
        """每个交易日开盘时刷新持仓、重置日内计数器"""
        self._current_date = date_str
        self._sold_today = 0
        self._refresh_position()
        logger.info(f"[{self.name}] 交易日 {date_str} 开始, 仓位={self._base_volume}股")

    def _refresh_position(self):
        """从状态管理器读取当日持仓"""
        try:
            if self._position_mgr:
                pos = self._position_mgr.get_position(self.stock_code)
                if pos is not None and pos.can_use_volume > 0:
                    self._base_volume = pos.can_use_volume
                    return

            # 回退：直接查询 trader
            if self._trader:
                pos = self._trader.query_position(self.stock_code)
                if pos is not None and pos.can_use_volume > 0:
                    self._base_volume = pos.can_use_volume
                    return

            logger.debug(f"[{self.name}] {self.stock_code} 无持仓")
        except Exception as e:
            logger.error(f"[{self.name}] 查询持仓失败: {e}")

    def on_bar(self, stock_code, bar):
        """收到新 K 线"""
        if stock_code != self.stock_code:
            return

        close = bar["close"]
        time_str = bar["time_str"]

        # 检测换日 → 触发日初始化
        bar_date = datetime.fromtimestamp(bar["time"] / 1000).strftime("%Y%m%d")
        if bar_date != self._current_date:
            self.on_day_start(bar_date)

        self._price_buffer.append(close)

        # SMA 尚未就绪
        if len(self._price_buffer) < self.sma_period:
            return

        # 计算 SMA 和偏离度
        self._sma = sum(self._price_buffer[-self.sma_period:]) / self.sma_period
        deviation = (close - self._sma) / self._sma

        time_int = time_str.replace(":", "")  # "HH:MM:SS" → "HHMMSS"

        # --- 收盘强制平仓 ---
        if time_int >= self.close_time:
            self._close_position(time_str)
            return

        # --- 卖出信号（先卖） ---
        if deviation > self.sell_threshold:
            self._sell_signal(close, deviation)

        # --- 买入信号（后买） ---
        elif deviation < self.buy_threshold:
            self._buy_signal(close, deviation)

    # ---- 内部方法 ----

    def _sell_signal(self, price, deviation):
        """价格偏高 → 卖出部分"""
        max_single_sell = int(self._base_volume * self.trade_ratio)

        # 还可以卖多少（不能超过总仓位 * 比例）
        can_sell = max_single_sell - self._sold_today
        if can_sell <= 0:
            return

        # 取整到 100 股（ETF 最小交易单位）
        sell_vol = max((can_sell // 100) * 100, 100)

        if sell_vol >= 100:
            order_id = self._trader.sell_market(self.stock_code, sell_vol)
            if order_id > 0:
                self._sold_today += sell_vol
                logger.info(
                    f"[{self.name}] 卖出信号: {self.stock_code} {sell_vol}股 "
                    f"@ {price:.3f}, 偏离={deviation:.4f}, SMA={self._sma:.3f}, "
                    f"累计净卖={self._sold_today}"
                )
                self._last_signal = "sell"

    def _buy_signal(self, price, deviation):
        """价格偏低 → 买回部分"""
        if self._sold_today <= 0:
            return  # 没有可买回的量

        max_single_buy = int(self._base_volume * self.trade_ratio)
        buy_vol = min(self._sold_today, max_single_buy)
        buy_vol = max((buy_vol // 100) * 100, 100)

        if buy_vol >= 100:
            order_id = self._trader.buy_market(self.stock_code, buy_vol)
            if order_id > 0:
                self._sold_today -= buy_vol
                logger.info(
                    f"[{self.name}] 买入信号: {self.stock_code} {buy_vol}股 "
                    f"@ {price:.3f}, 偏离={deviation:.4f}, SMA={self._sma:.3f}, "
                    f"剩余净卖={self._sold_today}"
                )
                self._last_signal = "buy"

    def _close_position(self, time_str):
        """收盘前强制买回/卖出，恢复满仓"""
        if self._sold_today == 0:
            logger.info(f"[{self.name}] 收盘 {time_str}，仓位已满")
            return

        if self._sold_today > 0:
            # 需要买回
            buy_vol = self._sold_today
            order_id = self._trader.buy_market(self.stock_code, buy_vol)
            if order_id > 0:
                logger.info(
                    f"[{self.name}] 收盘买回: {self.stock_code} {buy_vol}股, "
                    f"归位满仓"
                )
                self._sold_today = 0
        elif self._sold_today < 0:
            # 卖多了，需卖出多余部分（理论上不应发生）
            sell_vol = abs(self._sold_today)
            order_id = self._trader.sell_market(self.stock_code, sell_vol)
            if order_id > 0:
                logger.info(
                    f"[{self.name}] 收盘卖出多余: {self.stock_code} {sell_vol}股"
                )
                self._sold_today = 0
