import pymysql

conn = pymysql.connect(
    host="localhost", port=3306,
    user="root", password="root123",
    database="qmt_history", charset="utf8mb4"
)
cur = conn.cursor()

# 查看所有 binlog 文件
cur.execute("SHOW BINARY LOGS")
print("=== Binlog 文件列表 ===")
logs = cur.fetchall()
for r in logs:
    print(r)

# 查看最新的 binlog 事件（看看攻击时间）
if logs:
    latest_log = logs[-1][0]
    print(f"\n=== 最新 binlog: {latest_log} ===")
    cur.execute(f"SHOW BINLOG EVENTS IN '{latest_log}' LIMIT 30")
    for r in cur.fetchall():
        print(r)

conn.close()
