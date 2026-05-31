import pymysql

conn = pymysql.connect(
    host="localhost", port=3306,
    user="root", password="root123",
    database="qmt_history", charset="utf8mb4"
)
cur = conn.cursor()

# 检查 binlog 状态
cur.execute("SHOW VARIABLES LIKE '%log_bin%'")
print("=== Binlog 状态 ===")
for r in cur.fetchall():
    print(r)

# 检查 general log
cur.execute("SHOW VARIABLES LIKE '%general_log%'")
print("\n=== General Log ===")
for r in cur.fetchall():
    print(r)

# 检查 MySQL 数据目录
cur.execute("SHOW VARIABLES LIKE 'datadir'")
print("\n=== 数据目录 ===")
for r in cur.fetchall():
    print(r)

# 检查 innodb 文件
cur.execute("SHOW VARIABLES LIKE 'innodb_file_per_table'")
print("\n=== InnoDB file per table ===")
for r in cur.fetchall():
    print(r)

conn.close()
