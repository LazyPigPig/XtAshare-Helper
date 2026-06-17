# -*- coding: utf-8 -*-
"""下载所有ETF的过去10年日线数据"""
import csv, os, sys, time, logging
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from common.data_loader import DataLoader

UNIVERSE_FILE = "universe/etf_universe.csv"
DATA_DIR = "data/etf_daily"
os.makedirs(DATA_DIR, exist_ok=True)

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger(__name__)

# 读取universe
codes = []
with open(UNIVERSE_FILE, encoding="utf-8-sig") as f:
    for row in csv.DictReader(f):
        codes.append(row["股票代码"])
logger.info(f"共 {len(codes)} 只ETF")

# 已下载的
done = set()
for f in os.listdir(DATA_DIR):
    if f.endswith("_1d.csv"):
        done.add(f.replace("_1d.csv", ""))
logger.info(f"已下载: {len(done)} 只, 剩余: {len(codes)-len(done)} 只")

# 分批下载
batch_size = 50
remaining = [c for c in codes if c not in done]
total = len(remaining)
t0 = time.time()

for idx in range(0, total, batch_size):
    batch = remaining[idx:idx + batch_size]
    saved = DataLoader.download_to_csv(
        stock_codes=batch,
        period="1d",
        start_date="20160601",
        end_date="20260605",
        data_dir=DATA_DIR,
    )
    elapsed = time.time() - t0
    rate = (idx + len(batch)) / elapsed if elapsed > 0 else 0
    logger.info(f"进度: {idx+len(batch)}/{total} ({rate:.1f}只/秒), "
                f"已用{elapsed:.0f}s, 预计剩余{(total-idx-len(batch))/rate:.0f}s")

logger.info(f"完成! 共下载 {len(os.listdir(DATA_DIR))} 个文件到 {DATA_DIR}/")
