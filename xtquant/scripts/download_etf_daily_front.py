# -*- coding: utf-8 -*-
"""重新下载ETF数据 — 前复权"""
import csv, os, time, logging
from datetime import datetime
from xtquant import xtdata

DATA_DIR = "data/etf_daily"
UNIVERSE_FILE = "universe/etf_industry.csv"
logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger(__name__)

codes = []
with open(UNIVERSE_FILE, encoding="utf-8-sig") as f:
    for row in csv.DictReader(f):
        codes.append(row["股票代码"])

# 也加上全量ETF的所有代码，统一重新下载
all_codes = codes[:]
with open("universe/etf_universe_formal.csv", encoding="utf-8-sig") as f:
    for row in csv.DictReader(f):
        if row["股票代码"] not in all_codes:
            all_codes.append(row["股票代码"])

logger.info(f"共 {len(all_codes)} 只ETF需要下载(前复权)")

os.makedirs(DATA_DIR, exist_ok=True)

remaining = all_codes
logger.info(f"开始下载 {len(remaining)} 只...")

fields = ["time", "open", "high", "low", "close", "volume", "amount"]
t0 = time.time()
success = 0

for idx, code in enumerate(remaining):
    fpath = os.path.join(DATA_DIR, f"{code}_1d.csv")
    try:
        # 先确保数据已下载到xtdata缓存
        xtdata.download_history_data(code, "1d", "20160601", "20260605")
        
        # 用前复权获取
        raw = xtdata.get_market_data(
            field_list=fields,
            stock_list=[code],
            period="1d",
            start_time="20160601",
            end_time="20260605",
            count=-1,
            dividend_type="front",  # 前复权!
        )
        if not raw or raw.get("time") is None or raw["time"].empty:
            logger.warning(f"  [{idx+1}/{len(remaining)}] {code}: 无数据")
            continue

        stamps = raw["time"].loc[code].tolist()
        opens = raw["open"].loc[code].tolist()
        highs = raw["high"].loc[code].tolist()
        lows = raw["low"].loc[code].tolist()
        closes = raw["close"].loc[code].tolist()
        volumes = raw["volume"].loc[code].tolist()
        amounts = raw["amount"].loc[code].tolist()

        with open(fpath, "w", newline="", encoding="utf-8-sig") as f:
            w = csv.writer(f)
            w.writerow(["time", "open", "high", "low", "close", "volume", "amount"])
            for i in range(len(stamps)):
                w.writerow([stamps[i], opens[i], highs[i], lows[i],
                           closes[i], volumes[i], amounts[i]])

        success += 1
        elapsed = time.time() - t0
        rate = (idx + 1) / elapsed if elapsed > 0 else 0
        logger.info(f"  [{idx+1}/{len(remaining)}] {code} 保存 ({rate:.1f}只/秒)")

    except Exception as e:
        logger.error(f"  [{idx+1}/{len(remaining)}] {code}: {e}")

logger.info(f"完成! 成功: {success}, 失败: {len(remaining)-success}")
logger.info(f"总耗时: {time.time()-t0:.0f}s")
