# -*- coding: utf-8 -*-
"""
回测引擎：使用历史 CSV 数据模拟交易，事件驱动，按天切割。

用法：
    策略代码无需修改，注入模拟的 trader + managers 即可运行。
    on_bar() 收到的 bar 格式与实盘完全一致。
"""
import csv
import logging
import os
from collections import defaultdict, deque
from datetime import datetime
from threading import Lock

logger = logging.getLogger(__name__)

# 交易成本参数
COMMISSION_RATE = 0.0003   # 佣金 0.03%（ETF 通常较低）
STAMP_TAX_RATE = 0.0       # ETF 免印花税
SLIPPAGE = 0.0001           # 滑点 0.01%


# ============================================================
#  模拟数据对象（匹配 xttype 的接口子集）
# ============================================================

class MockPosition:
    """模拟持仓对象，供策略查询"""
    def __init__(self, stock_code, volume=0, can_use_volume=0, price=0.0):
        self.account_type = 2  # SECURITY_ACCOUNT
        self.account_id = ""
        self.stock_code = stock_code
        self.volume = volume          # 持仓总量
        self.can_use_volume = can_use_volume  # 可用量（可卖）
        self.open_price = price        # 均价
        self.market_value = volume * price  # 市值
        self.frozen_volume = 0
        self.on_road_volume = 0
        self.yesterday_volume = 0


class MockAsset:
    """模拟资产对象"""
    def __init__(self, cash=0.0, market_value=0.0):
        self.account_type = 2
        self.account_id = ""
        self.cash = cash
        self.frozen_cash = 0.0
        self.market_value = market_value
        self.total_asset = cash + market_value


class MockOrder:
    """模拟委托（简化）"""
    def __init__(self, stock_code, order_type, volume, price, order_id):
        self.account_id = ""
        self.stock_code = stock_code
        self.order_id = order_id
        self.order_sysid = ""
        self.order_time = datetime.now().strftime("%H%M%S")
        self.order_type = 23 if order_type == "buy" else 24
        self.order_volume = volume
        self.price_type = 5  # LATEST_PRICE
        self.price = price
        self.traded_volume = 0
        self.traded_price = 0.0
        self.order_status = 50  # ORDER_REPORTED
        self.status_msg = ""
        self.strategy_name = ""
        self.order_remark = ""


class MockTrade:
    """模拟成交"""
    def __init__(self, stock_code, order_type, volume, price, order_id, traded_id,
                 date="", time_str=""):
        self.account_id = ""
        self.stock_code = stock_code
        self.order_type = 23 if order_type == "buy" else 24
        self.traded_id = traded_id
        self.traded_time = time_str
        self.trade_date = date
        self.traded_price = price
        self.traded_volume = volume
        self.traded_amount = volume * price
        self.order_id = order_id
        self.order_sysid = ""
        self.strategy_name = ""
        self.order_remark = ""


# ============================================================
#  模拟交易器（替代 Trader）
# ============================================================

class SimulatedTrader:
    """
    模拟交易器，匹配 Trader 的接口签名。
    不下真实单，而是记录委托，由 BacktestEngine 撮合。
    """

    def __init__(self, engine):
        self._engine = engine
        self._next_id = 1

    def buy_market(self, stock_code, volume):
        """模拟市价买入"""
        oid = self._next_id
        self._next_id += 1
        self._engine._pending_buys.append((stock_code, volume, oid))
        return oid

    def sell_market(self, stock_code, volume):
        """模拟市价卖出"""
        oid = self._next_id
        self._next_id += 1
        self._engine._pending_sells.append((stock_code, volume, oid))
        return oid

    def buy(self, stock_code, price, volume, price_type=None):
        return self.buy_market(stock_code, volume)

    def sell(self, stock_code, price, volume, price_type=None):
        return self.sell_market(stock_code, volume)

    def cancel_order(self, order_id):
        return -1  # 回测不支持撤单

    def query_asset(self):
        return self._engine._sim_asset

    def query_position(self, stock_code):
        return self._engine._sim_positions.get(stock_code)

    def query_positions(self):
        return list(self._engine._sim_positions.values())

    def query_orders(self, cancelable_only=False):
        return []

    def query_trades(self):
        return []

    @property
    def account(self):
        return None

    @property
    def xt_trader(self):
        return None


# ============================================================
#  模拟状态管理器（替代 PositionManager / AssetManager / OrderManager）
# ============================================================

class SimPositionManager:
    """模拟持仓管理器"""
    def __init__(self, engine):
        self._engine = engine

    def get_position(self, stock_code):
        return self._engine._sim_positions.get(stock_code)

    def get_position_qty(self, stock_code):
        pos = self.get_position(stock_code)
        return pos.volume if pos else 0

    def get_can_use_qty(self, stock_code):
        pos = self.get_position(stock_code)
        return pos.can_use_volume if pos else 0

    def get_all_positions(self):
        return list(self._engine._sim_positions.values())

    def get_stock_codes(self):
        return list(self._engine._sim_positions.keys())

    def refresh(self, trader=None):
        pass  # 回测中由引擎管理

    def has_position(self, stock_code):
        return self.get_position_qty(stock_code) > 0


class SimAssetManager:
    """模拟资金管理器"""
    def __init__(self, engine):
        self._engine = engine

    def get_asset(self):
        return self._engine._sim_asset

    def get_cash(self):
        return self._engine._cash

    def get_total_asset(self):
        return self._engine._cash + self._engine._calc_market_value()

    def get_market_value(self):
        return self._engine._calc_market_value()

    def refresh(self, trader=None):
        pass  # 回测中由引擎管理


class SimOrderManager:
    """模拟订单管理器"""
    def __init__(self, engine):
        self._engine = engine

    def get_order(self, order_id):
        return None

    def get_active_orders(self):
        return []

    def get_all_orders(self):
        return list(self._engine._filled_orders)

    def get_trades(self, stock_code=None):
        trades = self._engine._trades
        if stock_code:
            return [t for t in trades if t.stock_code == stock_code]
        return list(trades)


# ============================================================
#  回测引擎主类
# ============================================================

class BacktestEngine:
    """
    回测引擎

    加载 CSV 历史数据 → 按交易日分组 → 逐日逐 bar 驱动策略。
    不下真实单，模拟撮合、记录成交、更新仓位和资金。

    用法:
        engine = BacktestEngine(config, IntradayReverseTStrategy, initial_cash=1000000)
        engine.load_csv_data("data/")
        engine.run()
        engine.print_summary()
    """

    def __init__(self, config, strategy_class, initial_cash=1000000.0):
        self.config = config
        self.strategy_class = strategy_class
        self.initial_cash = initial_cash

        # --- 引擎状态（跨日） ---
        self._cash = initial_cash
        self._positions = {}       # {stock_code: volume}

        # --- 日内状态（逐 bar 重置） ---
        self._pending_buys = []    # [(stock_code, volume, order_id)]
        self._pending_sells = []

        # --- 模拟对象供策略使用 ---
        self._sim_trader = SimulatedTrader(self)
        self._sim_positions = {}   # {stock_code: MockPosition}
        self._sim_asset = MockAsset(cash=initial_cash)

        # --- 回测记录 ---
        self._filled_orders = []   # MockOrder
        self._trades = []           # MockTrade
        self._daily_log = []       # [{date, end_cash, end_pos, pnl, ...}]
        self._price_buffer = []    # 累计所有 bar 的 close 用于预热

        # --- 策略实例 ---
        self._strategy = None
        self._stock_code = config.STOCK_POOL[0]

    def load_csv_data(self, csv_dir, period="1m"):
        """
        从 CSV 目录加载指定周期的数据，按交易日分组。

        :param csv_dir: data/ 目录
        :param period: K线周期 "1m", "5m", "1d"，用于匹配文件名
        :return: {YYYYMMDD: [bar_dict, ...]} 按日期升序
        """
        suffix = f"_{period}.csv"
        csv_files = sorted([
            f for f in os.listdir(csv_dir)
            if f.endswith(suffix) and not f.startswith(".")
        ])

        if not csv_files:
            raise FileNotFoundError(
                f"在 {csv_dir} 下未找到 *{suffix} 文件"
            )

        daily_bars = defaultdict(list)

        for filename in csv_files:
            filepath = os.path.join(csv_dir, filename)
            logger.info(f"[Backtest] 加载 {filename}")

            with open(filepath, "r", encoding="utf-8-sig") as f:
                reader = csv.DictReader(f)
                for row in reader:
                    try:
                        ts = int(row["time"])
                        dt = datetime.fromtimestamp(ts / 1000)
                        date_key = dt.strftime("%Y%m%d")
                        bar = {
                            "time": ts,
                            "time_str": dt.strftime("%H:%M:%S"),
                            "_date": date_key,
                            "open": float(row["open"]),
                            "high": float(row["high"]),
                            "low": float(row["low"]),
                            "close": float(row["close"]),
                            "volume": float(row.get("volume", 0)),
                            "amount": float(row.get("amount", 0)),
                        }
                        daily_bars[date_key].append(bar)
                    except (ValueError, KeyError) as e:
                        logger.debug(f"[Backtest] 跳过无效行: {e}")
                        continue

        # 每天内部按时间排序
        for key in daily_bars:
            daily_bars[key].sort(key=lambda b: b["time"])

        # 按日期排序
        self._daily_bars = dict(sorted(daily_bars.items()))
        logger.info(
            f"[Backtest] 加载完成: {len(self._daily_bars)} 个交易日, "
            f"共 {sum(len(b) for b in self._daily_bars.values())} 根 bar"
        )
        return self._daily_bars

    # ---- 运行 ----

    def run(self, warmup_bars=60):
        """
        执行回测

        :param warmup_bars: 从首个交易日取前 N 根 bar 预热 SMA 缓冲区
        """
        if not hasattr(self, "_daily_bars") or not self._daily_bars:
            raise RuntimeError("请先调用 load_csv_data() 加载数据")

        stock_code = self._stock_code

        # --- 预热价格缓冲区 ---
        all_bars = []
        for bars in self._daily_bars.values():
            all_bars.extend(bars)
        warmup = [b["close"] for b in all_bars[:warmup_bars]]

        # --- 创建策略实例，注入模拟对象 ---
        self._strategy = self.strategy_class(self.config)
        self._strategy.set_trader(self._sim_trader)
        self._strategy.set_managers(
            order_mgr=SimOrderManager(self),
            position_mgr=SimPositionManager(self),
            asset_mgr=SimAssetManager(self),
        )

        # 直接填充价格缓冲区（跳过 prepare 中的 DataLoader 调用）
        self._strategy._price_buffer = list(warmup)
        logger.info(f"[Backtest] 预热缓冲区: {len(warmup)} 条, "
                     f"SMA({self.config.SMA_PERIOD}) 已就绪")

        # --- 逐日回测 ---
        date_list = list(self._daily_bars.keys())
        total_days = len(date_list)

        # --- 初始建仓：第一天开盘买入满仓 ---
        first_date = date_list[0]
        first_bars = self._daily_bars[first_date]
        first_bar = first_bars[0]
        init_price = first_bar["close"]
        init_qty = int(self._cash * 0.9 / init_price / 100) * 100
        self._positions[stock_code] = init_qty
        self._cash -= init_qty * init_price
        logger.info(
            f"[Backtest] 初始建仓: {stock_code} {init_qty}股 @ {init_price:.3f}, "
            f"花费 {init_qty * init_price:.2f}, 剩余现金 {self._cash:.2f}"
        )

        for day_idx, date_key in enumerate(date_list, 1):
            bars = self._daily_bars[date_key]
            self._run_day(date_key, bars, stock_code)
            logger.info(f"[Backtest] [{day_idx}/{total_days}] {date_key} 完成, "
                         f"现金={self._cash:.2f}, 市值={self._calc_market_value():.2f}")

        # --- 最终清算（以最后一日收盘价平仓） ---
        self._liquidate(last_bars=all_bars[-warmup_bars:] if len(all_bars) > warmup_bars else all_bars)

    def _run_day(self, date_key, bars, stock_code):
        """运行一个交易日"""
        # 先更新模拟持仓/资产到当日开盘状态
        self._update_sim_state(bars[0])

        # 再通知策略：新的一天开始（策略会读取持仓）
        self._strategy.on_day_start(date_key)

        for bar in bars:
            # 清空待处理委托
            self._pending_buys = []
            self._pending_sells = []

            # 驱动策略
            self._strategy.on_bar(stock_code, bar)

            # 撮合委托
            self._fill_orders(bar)

        # 日终快照
        end_bar = bars[-1]
        end_price = end_bar["close"]
        self._daily_log.append({
            "date": date_key,
            "cash": self._cash,
            "position": self._positions.get(stock_code, 0),
            "price": end_price,
            "market_value": self._positions.get(stock_code, 0) * end_price,
            "total_asset": self._cash + self._positions.get(stock_code, 0) * end_price,
        })

    def _fill_orders(self, bar):
        """以当前 bar 的 close 价撮合待处理委托"""
        fill_price = bar["close"]
        bar_date = bar.get("_date", "")
        bar_time = bar.get("time_str", "")

        # 处理卖出（先卖后买，先处理卖）
        for stock_code, volume, oid in self._pending_sells:
            if stock_code != self._stock_code:
                continue
            current_qty = self._positions.get(stock_code, 0)
            actual_sell = min(volume, current_qty)
            if actual_sell <= 0:
                continue

            amount = actual_sell * fill_price
            commission = amount * (COMMISSION_RATE + STAMP_TAX_RATE)
            slippage_cost = amount * SLIPPAGE
            net_cash = amount - commission - slippage_cost

            # 更新状态
            self._positions[stock_code] = current_qty - actual_sell
            self._cash += net_cash

            self._trades.append(MockTrade(
                stock_code, "sell", actual_sell, fill_price, oid, len(self._trades) + 1,
                date=bar_date, time_str=bar_time
            ))
            # 同时记录为订单（供 order_mgr.get_trades 查询）
            self._filled_orders.append(MockOrder(
                stock_code, "sell", actual_sell, fill_price, oid
            ))

        # 处理买入
        for stock_code, volume, oid in self._pending_buys:
            if stock_code != self._stock_code:
                continue
            amount = volume * fill_price
            commission = amount * COMMISSION_RATE
            slippage_cost = amount * SLIPPAGE
            total_cost = amount + commission + slippage_cost

            if total_cost > self._cash:
                logger.debug(f"[Backtest] 资金不足: 需要 {total_cost:.2f}, 可用 {self._cash:.2f}")
                # 按可用资金折算可买数量（取整到 100 股）
                max_buy = int((self._cash - 1) / (fill_price * (1 + COMMISSION_RATE + SLIPPAGE)))
                max_buy = (max_buy // 100) * 100
                if max_buy < 100:
                    continue
                volume = max_buy
                amount = volume * fill_price
                commission = amount * COMMISSION_RATE
                slippage_cost = amount * SLIPPAGE
                total_cost = amount + commission + slippage_cost

            # 更新状态
            current_qty = self._positions.get(stock_code, 0)
            self._positions[stock_code] = current_qty + volume
            self._cash -= total_cost

            self._trades.append(MockTrade(
                stock_code, "buy", volume, fill_price, oid, len(self._trades) + 1,
                date=bar_date, time_str=bar_time
            ))
            self._filled_orders.append(MockOrder(
                stock_code, "buy", volume, fill_price, oid
            ))

    def _update_sim_state(self, first_bar):
        """更新模拟持仓/资产状态到策略可见"""
        stock_code = self._stock_code
        price = first_bar["close"]
        qty = self._positions.get(stock_code, 0)

        # 更新模拟持仓
        if qty > 0:
            pos = MockPosition(
                stock_code=stock_code,
                volume=qty,
                can_use_volume=qty,
                price=price,
            )
        else:
            pos = MockPosition(stock_code=stock_code, volume=0, can_use_volume=0)
        self._sim_positions[stock_code] = pos

        # 更新模拟资产
        self._sim_asset = MockAsset(
            cash=self._cash,
            market_value=qty * price,
        )

    def _liquidate(self, last_bars):
        """回测结束按最后均价平仓清算"""
        stock_code = self._stock_code
        qty = self._positions.get(stock_code, 0)
        if qty == 0:
            return

        # 取最后几根 bar 的均价作为清算价
        avg_price = sum(b["close"] for b in last_bars) / len(last_bars)
        amount = qty * avg_price
        commission = amount * COMMISSION_RATE
        self._cash += amount - commission
        self._positions[stock_code] = 0
        self._update_sim_state(last_bars[-1] if last_bars else None)

        logger.info(f"[Backtest] 清算: {stock_code} {qty}股 @ {avg_price:.3f}, "
                     f"最终现金={self._cash:.2f}")

    def _calc_market_value(self):
        """计算当前持仓市值"""
        stock_code = self._stock_code
        qty = self._positions.get(stock_code, 0)
        if qty == 0:
            return 0.0
        # 用回测中最后一笔成交价近似
        return qty * (self._daily_log[-1]["price"] if self._daily_log else 0)

    # ---- 结果输出 ----

    def print_summary(self):
        """打印回测结果汇总"""
        logger.info("=" * 60)
        logger.info("回测结果汇总")
        logger.info("=" * 60)

        initial = self.initial_cash
        final = self._cash
        pnl = final - initial

        logger.info(f"初始资金: {initial:,.2f}")
        logger.info(f"最终资金: {final:,.2f}")
        logger.info(f"总盈亏:   {pnl:+,.2f}  ({pnl / initial * 100:+.2f}%)")
        logger.info(f"总交易天数: {len(self._daily_log)}")
        logger.info(f"总成交笔数: {len(self._trades)}")

        if len(self._daily_log) > 0:
            start_date = self._daily_log[0]["date"]
            end_date = self._daily_log[-1]["date"]
            logger.info(f"回测区间: {start_date} ~ {end_date}")

        if self._trades:
            total_commission = sum(
                t.traded_amount * COMMISSION_RATE for t in self._trades
            )
            logger.info(f"总佣金: {total_commission:,.2f}")

        logger.info("=" * 60)

        # 打印最近 5 天的日终快照
        logger.info("最近交易日快照:")
        logger.info(f"{'日期':<10} {'现金':>10} {'持仓':>8} {'收盘价':>8} {'市值':>10} {'总资产':>12}")
        for snap in self._daily_log[-5:]:
            total = snap["cash"] + snap["market_value"]
            logger.info(
                f"{snap['date']:<10} {snap['cash']:>10.2f} {snap['position']:>8} "
                f"{snap['price']:>8.3f} {snap['market_value']:>10.2f} {total:>12.2f}"
            )

    def export_trades_csv(self, filepath="backtest_trades.csv"):
        """导出成交明细"""
        if not self._trades:
            logger.warning("[Backtest] 无成交记录可导出")
            return

        with open(filepath, "w", newline="", encoding="utf-8-sig") as f:
            writer = csv.writer(f)
            writer.writerow(["序号", "日期", "时间", "股票", "方向", "价格", "数量", "金额", "佣金"])
            for i, t in enumerate(self._trades, 1):
                side = "买入" if t.order_type == 23 else "卖出"
                commission = t.traded_amount * COMMISSION_RATE
                writer.writerow([i, t.trade_date, t.traded_time, t.stock_code, side,
                                 f"{t.traded_price:.3f}", t.traded_volume,
                                 f"{t.traded_amount:.2f}", f"{commission:.2f}"])
        logger.info(f"[Backtest] 成交明细已导出: {filepath}")

    def export_daily_csv(self, filepath="backtest_daily.csv"):
        """导出日终快照"""
        if not self._daily_log:
            logger.warning("[Backtest] 无日终数据可导出")
            return

        with open(filepath, "w", newline="", encoding="utf-8-sig") as f:
            writer = csv.writer(f)
            writer.writerow(["日期", "现金", "持仓", "收盘价", "市值", "总资产", "盈亏"])
            initial = self.initial_cash
            for snap in self._daily_log:
                total = snap["cash"] + snap["market_value"]
                pnl = total - initial
                writer.writerow([
                    snap["date"],
                    f"{snap['cash']:.2f}",
                    snap["position"],
                    f"{snap['price']:.3f}",
                    f"{snap['market_value']:.2f}",
                    f"{total:.2f}",
                    f"{pnl:.2f}",
                ])
        logger.info(f"[Backtest] 日终快照已导出: {filepath}")
