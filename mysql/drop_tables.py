"""
清空现有表，再重新导入 binlog SQL
binlog 自带建表语句，会 DROP + CREATE，不需要提前建表
"""
import pymysql

conn = pymysql.connect(host='localhost', port=3306, user='root', password='root123',
                       database='qmt_history', charset='utf8mb4')
cur = conn.cursor()
conn.autocommit(True)

cur.execute("SET FOREIGN_KEY_CHECKS=0")
for tbl in ['stock_price', 'index_price', 'fund_price']:
    try:
        cur.execute(f"DROP TABLE IF EXISTS `{tbl}`")
        print(f"[OK] DROP TABLE {tbl}")
    except Exception as e:
        print(f"[WARN] {tbl}: {e}")
cur.execute("SET FOREIGN_KEY_CHECKS=1")
conn.close()
print("表已清除，可以重新导入")
