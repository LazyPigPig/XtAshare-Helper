"""
QMT 历史行情数据导入 MySQL
数据库: qmt_history
表: stock_price / fund_price / index_price
"""

import os
import sys
import pymysql
import pandas as pd
from pathlib import Path
sys.stdout.reconfigure(encoding='utf-8')

# ========== 配置 ==========
DB_CONFIG = {
    'host': 'localhost',
    'port': 3306,
    'user': 'root',
    'password': 'root123',
    'charset': 'utf8mb4',
}
DB_NAME = 'qmt_history'
DATA_ROOT = r'C:\historydataqmt'

# 各类别对应的表名
CATEGORIES = {
    'stock': 'stock_price',
    'fund':  'fund_price',
    'index': 'index_price',
}

# ========== 建库建表 ==========
def init_db(conn):
    with conn.cursor() as cur:
        cur.execute(f"CREATE DATABASE IF NOT EXISTS `{DB_NAME}` DEFAULT CHARSET utf8mb4;")
        cur.execute(f"USE `{DB_NAME}`;")
        for table in CATEGORIES.values():
            cur.execute(f"""
                CREATE TABLE IF NOT EXISTS `{table}` (
                    `code`    VARCHAR(20)    NOT NULL COMMENT '标的代码',
                    `timetag` DATE           NOT NULL COMMENT '交易日',
                    `open`    DECIMAL(16,4)  COMMENT '开盘价',
                    `high`    DECIMAL(16,4)  COMMENT '最高价',
                    `low`     DECIMAL(16,4)  COMMENT '最低价',
                    `close`   DECIMAL(16,4)  COMMENT '收盘价',
                    `volumn`  DECIMAL(20,2)  COMMENT '成交量',
                    `amount`  DECIMAL(24,2)  COMMENT '成交额',
                    PRIMARY KEY (`code`, `timetag`)
                ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
            """)
    conn.commit()
    print(f"✅ 数据库 `{DB_NAME}` 及表结构已就绪")

# ========== 导入单个文件 ==========
def import_file(cur, table, csv_path):
    code = Path(csv_path).stem.replace('price_', '')
    try:
        df = pd.read_csv(csv_path, dtype=str, skip_blank_lines=True)
        df = df.dropna(subset=['timetag'])
        df = df[df['timetag'].str.match(r'^\d{8}$')]  # 过滤非日期行
        if df.empty:
            return 0

        # 格式化日期 20231103 -> 2023-11-03
        df['timetag'] = pd.to_datetime(df['timetag'], format='%Y%m%d').dt.strftime('%Y-%m-%d')
        df.insert(0, 'code', code)

        rows = [tuple(r) for r in df[['code','timetag','open','high','low','close','volumn','amount']].itertuples(index=False)]

        sql = f"""
            INSERT INTO `{table}` (code,timetag,open,high,low,close,volumn,amount)
            VALUES (%s,%s,%s,%s,%s,%s,%s,%s)
            ON DUPLICATE KEY UPDATE
                open=VALUES(open), high=VALUES(high), low=VALUES(low),
                close=VALUES(close), volumn=VALUES(volumn), amount=VALUES(amount)
        """
        cur.executemany(sql, rows)
        return len(rows)
    except Exception as e:
        print(f"  ⚠️  {csv_path}: {e}")
        return 0

# ========== 主流程 ==========
def main():
    conn = pymysql.connect(**DB_CONFIG)
    init_db(conn)
    conn.select_db(DB_NAME)

    total_rows = 0
    for category, table in CATEGORIES.items():
        folder = os.path.join(DATA_ROOT, category)
        if not os.path.isdir(folder):
            print(f"⚠️  目录不存在: {folder}")
            continue

        files = [f for f in os.listdir(folder) if f.endswith('.csv')]
        print(f"\n📂 {category}: 共 {len(files)} 个文件，开始导入...")

        with conn.cursor() as cur:
            for i, fname in enumerate(files, 1):
                fpath = os.path.join(folder, fname)
                n = import_file(cur, table, fpath)
                total_rows += n
                if i % 500 == 0 or i == len(files):
                    conn.commit()
                    print(f"   进度: {i}/{len(files)}  已写入行数: {total_rows:,}")

    conn.commit()
    conn.close()
    print(f"\n🎉 全部导入完成！累计写入 {total_rows:,} 行数据")

if __name__ == '__main__':
    main()
