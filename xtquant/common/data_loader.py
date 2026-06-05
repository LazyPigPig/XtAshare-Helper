# -*- coding: utf-8 -*-
"""
历史行情数据加载模块

下载和获取历史 K 线数据，用于策略初始化预热。
支持命令行批量下载到 CSV。
"""
import argparse
import csv
import logging
import os
import sys
from datetime import datetime, timedelta

from xtquant import xtdata

logger = logging.getLogger(__name__)


class DataLoader:
    """历史行情加载器"""

    @staticmethod
    def download(stock_code, period, days_back=5, start_date="", end_date=""):
        """
        下载指定股票的历史行情数据到本地缓存

        :param stock_code: e.g. "510500.SH"
        :param period: K线周期 "1m", "5m", "1d"
        :param days_back: 下载最近 N 天的数据（仅当 start_date 为空时生效）
        :param start_date: 起始日期 YYYYMMDD，优先于 days_back
        :param end_date: 结束日期 YYYYMMDD，为空时默认今天
        :return: bool
        """
        if not end_date:
            end_date = datetime.now().strftime("%Y%m%d")

        if start_date:
            start_str = start_date
            end_str = end_date
            logger.info(f"[DataLoader] 下载历史数据: {stock_code}, {period}, {start_str}~{end_str}")
        else:
            end = datetime.now()
            start = end - timedelta(days=days_back)
            start_str = start.strftime("%Y%m%d")
            end_str = end.strftime("%Y%m%d")
            logger.info(f"[DataLoader] 下载历史数据: {stock_code}, {period}, {start_str}~{end_str}")

        try:
            xtdata.download_history_data(stock_code, period, start_str, end_str)
            logger.info(f"[DataLoader] 下载完成: {stock_code}")
            return True
        except Exception as e:
            logger.error(f"[DataLoader] 下载失败: {e}")
            return False

    @staticmethod
    def get_bars(stock_code, period, count=60):
        """
        获取最近 N 根 K 线的**收盘价列表**（用于策略 SMA 预热）

        :param stock_code: e.g. "510500.SH"
        :param period: K线周期 "1m", "5m"
        :param count: 需要的 K 线根数
        :return: List[float] 按时间先后排列，空列表表示失败
        """
        try:
            raw = xtdata.get_market_data(
                field_list=["close"],
                stock_list=[stock_code],
                period=period,
                count=count,
            )
            close_df = raw.get("close")
            if close_df is None or close_df.empty:
                logger.warning(f"[DataLoader] 未获取到 {stock_code} {period} 行情数据")
                return []

            prices = close_df.loc[stock_code].dropna().tolist()
            logger.info(f"[DataLoader] 获取 {stock_code} {period} {count}根 bar, 实得 {len(prices)} 条")
            return prices

        except Exception as e:
            logger.exception(f"[DataLoader] 获取历史行情异常: {e}")
            return []

    @staticmethod
    def get_bars_detailed(stock_code, period, count=60):
        """
        获取最近 N 根 K 线的**详细数据**（含 time/open/high/low/close/volume/amount/settle/openInterest）

        :param stock_code: e.g. "510500.SH"
        :param period: K线周期
        :param count: 需要的 K 线根数
        :return: List[dict]，按时间先后排列
        """
        fields = ["time", "open", "high", "low", "close", "volume", "amount", "settle", "openInterest"]
        try:
            raw = xtdata.get_market_data(
                field_list=fields,
                stock_list=[stock_code],
                period=period,
                count=count,
            )
            if not raw:
                return []

            # 各字段 DataFrame 的 columns 是时间戳
            time_cols = raw.get("time", None)
            if time_cols is None or time_cols.empty:
                return []

            timestamps = time_cols.loc[stock_code].tolist()
            opens = raw["open"].loc[stock_code].tolist()
            highs = raw["high"].loc[stock_code].tolist()
            lows = raw["low"].loc[stock_code].tolist()
            closes = raw["close"].loc[stock_code].tolist()
            volumes = raw["volume"].loc[stock_code].tolist()
            amounts = raw["amount"].loc[stock_code].tolist()
            settles = raw["settle"].loc[stock_code].tolist() if "settle" in raw else [0.0] * len(timestamps)
            open_interests = raw["openInterest"].loc[stock_code].tolist() if "openInterest" in raw else [0] * len(timestamps)

            bars = []
            for i in range(len(timestamps)):
                bars.append(
                    {
                        "time": timestamps[i],
                        "time_str": datetime.fromtimestamp(timestamps[i] / 1000).strftime("%Y-%m-%d %H:%M:%S"),
                        "open": float(opens[i]),
                        "high": float(highs[i]),
                        "low": float(lows[i]),
                        "close": float(closes[i]),
                        "volume": float(volumes[i]) if volumes[i] else 0.0,
                        "amount": float(amounts[i]) if amounts[i] else 0.0,
                        "settle": float(settles[i]) if settles[i] else 0.0,
                        "openInterest": int(open_interests[i]) if open_interests[i] else 0,
                    }
                )

            logger.info(f"[DataLoader] 获取 {stock_code} 详细 bar x {len(bars)} 条")
            return bars

        except Exception as e:
            logger.exception(f"[DataLoader] 获取详细行情异常: {e}")
            return []

    @staticmethod
    def get_bars_detailed_range(stock_code, period, start_date, end_date=""):
        """
        获取指定日期范围内的 K 线详细数据

        :param stock_code: e.g. "510500.SH"
        :param period: K线周期 "1m", "5m", "1d"
        :param start_date: 起始日期 YYYYMMDD
        :param end_date: 结束日期 YYYYMMDD，为空时默认今天
        :return: List[dict]，按时间先后排列
        """
        if not end_date:
            end_date = datetime.now().strftime("%Y%m%d")

        fields = ["time", "open", "high", "low", "close", "volume", "amount", "settle", "openInterest"]
        try:
            raw = xtdata.get_market_data(
                field_list=fields,
                stock_list=[stock_code],
                period=period,
                start_time=start_date,
                end_time=end_date,
                count=-1,
            )
            if not raw:
                logger.warning(f"[DataLoader] 范围查询无结果: {stock_code} {start_date}~{end_date}")
                return []

            time_cols = raw.get("time", None)
            if time_cols is None or time_cols.empty:
                return []

            timestamps = time_cols.loc[stock_code].tolist()
            opens = raw["open"].loc[stock_code].tolist()
            highs = raw["high"].loc[stock_code].tolist()
            lows = raw["low"].loc[stock_code].tolist()
            closes = raw["close"].loc[stock_code].tolist()
            volumes = raw["volume"].loc[stock_code].tolist()
            amounts = raw["amount"].loc[stock_code].tolist()
            settles = raw["settle"].loc[stock_code].tolist() if "settle" in raw else [0.0] * len(timestamps)
            open_interests = raw["openInterest"].loc[stock_code].tolist() if "openInterest" in raw else [0] * len(timestamps)

            bars = []
            for i in range(len(timestamps)):
                bars.append(
                    {
                        "time": timestamps[i],
                        "time_str": datetime.fromtimestamp(timestamps[i] / 1000).strftime("%Y-%m-%d %H:%M:%S"),
                        "open": float(opens[i]),
                        "high": float(highs[i]),
                        "low": float(lows[i]),
                        "close": float(closes[i]),
                        "volume": float(volumes[i]) if volumes[i] else 0.0,
                        "amount": float(amounts[i]) if amounts[i] else 0.0,
                        "settle": float(settles[i]) if settles[i] else 0.0,
                        "openInterest": int(open_interests[i]) if open_interests[i] else 0,
                    }
                )

            logger.info(f"[DataLoader] 范围获取 {stock_code} {period} bar x {len(bars)} 条")
            return bars

        except Exception as e:
            logger.exception(f"[DataLoader] 范围获取详细行情异常: {e}")
            return []

    @staticmethod
    def download_to_csv(stock_codes, period="1m", days_back=5, data_dir="data",
                        count=0, start_date="", end_date=""):
        """
        下载多个股票的历史 K 线数据并保存为 CSV 文件

        :param stock_codes: List[str]，股票代码列表
        :param period: K线周期
        :param days_back: 下载最近 N 天（仅当 start_date 为空时生效）
        :param data_dir: CSV 输出目录
        :param count: K 线根数，0 = 按天数估算或全部（当 start_date 非空时）
        :param start_date: 起始日期 YYYYMMDD，优先于 days_back
        :param end_date: 结束日期 YYYYMMDD，为空时默认今天
        :return: 文件路径列表
        """
        os.makedirs(data_dir, exist_ok=True)
        saved = []

        # 使用 start_date 模式还是 days_back 模式
        use_range = bool(start_date)

        if not end_date:
            end_date = datetime.now().strftime("%Y%m%d")

        for stock_code in stock_codes:
            logger.info(f"[DataLoader] 处理 {stock_code} ...")

            # 下载数据到缓存
            if use_range:
                DataLoader.download(stock_code, period, start_date=start_date, end_date=end_date)
            else:
                DataLoader.download(stock_code, period, days_back=days_back)

            # 获取 bar 数据
            if use_range:
                bars = DataLoader.get_bars_detailed_range(stock_code, period, start_date, end_date)
            else:
                # 估算 count
                if period == "1m":
                    est_count = 240 * days_back
                elif period == "5m":
                    est_count = 48 * days_back
                elif period == "1d":
                    est_count = days_back
                else:
                    est_count = 240 * days_back
                fetch_count = count if count > 0 else est_count
                bars = DataLoader.get_bars_detailed(stock_code, period, count=fetch_count)

            if not bars:
                logger.warning(f"[DataLoader] {stock_code} 无数据，跳过")
                continue

            # 写出 CSV
            filename = f"{stock_code}_{period}.csv"
            filepath = os.path.join(data_dir, filename)
            with open(filepath, "w", newline="", encoding="utf-8-sig") as f:
                writer = csv.DictWriter(
                    f,
                    fieldnames=["time", "time_str", "open", "high", "low", "close", "volume", "amount", "settle", "openInterest"],
                )
                writer.writeheader()
                writer.writerows(bars)

            logger.info(f"[DataLoader] 已保存 {filepath} ({len(bars)} 条)")
            saved.append(filepath)

        return saved


def setup_logging():
    """配置日志输出到终端"""
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(message)s",
        datefmt="%H:%M:%S",
        handlers=[logging.StreamHandler(sys.stdout)],
    )


def main():
    """命令行入口: python data_loader.py [选项]"""
    parser = argparse.ArgumentParser(description="下载 QMT 历史行情数据到 CSV")

    parser.add_argument(
        "stock_codes",
        nargs="+",
        help="股票代码列表，e.g. 510500.SH 600000.SH",
    )
    parser.add_argument(
        "-p", "--period",
        default="1m",
        choices=["tick", "1m", "5m", "15m", "30m", "1h", "1d"],
        help="K线周期 (default: 1m)",
    )
    parser.add_argument(
        "-d", "--days-back",
        type=int,
        default=5,
        help="下载最近 N 天的数据 (default: 5)",
    )
    parser.add_argument(
        "-c", "--count",
        type=int,
        default=0,
        help="获取的 K 线根数，0=根据天数自动估算 (default: 0)",
    )
    parser.add_argument(
        "-o", "--output-dir",
        default="data",
        help="CSV 输出目录 (default: data/)",
    )
    parser.add_argument(
        "-s", "--start-date",
        default="",
        help="起始日期 YYYYMMDD，e.g. 20160529，优先于 --days-back",
    )
    parser.add_argument(
        "-e", "--end-date",
        default="",
        help="结束日期 YYYYMMDD，默认今天 (default: 当日)",
    )

    args = parser.parse_args()

    setup_logging()
    logger.info("=" * 50)
    logger.info("历史行情下载工具")
    logger.info(f"标的: {args.stock_codes}")
    logger.info(f"周期: {args.period}")
    if args.start_date:
        logger.info(f"时间范围: {args.start_date} ~ {args.end_date or '今天'}")
    else:
        logger.info(f"天数: {args.days_back}")
    logger.info("=" * 50)

    saved = DataLoader.download_to_csv(
        stock_codes=args.stock_codes,
        period=args.period,
        days_back=args.days_back,
        data_dir=args.output_dir,
        count=args.count,
        start_date=args.start_date,
        end_date=args.end_date,
    )

    logger.info(f"完成，共保存 {len(saved)} 个文件到 {args.output_dir}/")
    for f in saved:
        logger.info(f"  {f}")


if __name__ == "__main__":
    main()
