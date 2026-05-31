import pymysql

# 先读 binlog000006 开头，获取建表 SQL
conn = pymysql.connect(
    host="localhost", port=3306,
    user="root", password="root123",
    database="qmt_history", charset="utf8mb4"
)
cur = conn.cursor()

# 找到 stock_price 和 index_price 建表的 binlog 事件
cur.execute("SHOW BINLOG EVENTS IN '10_0_28_6-bin.000006' LIMIT 50")
events = cur.fetchall()
for r in events:
    if r[2] == "Query":
        info = str(r[5])
        if "CREATE TABLE" in info or "CREATE DATABASE" in info:
            print(f"pos={r[1]}  {info[:200]}")
            print()

conn.close()
