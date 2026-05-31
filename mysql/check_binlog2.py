import pymysql

conn = pymysql.connect(
    host="localhost", port=3306,
    user="root", password="root123",
    database="qmt_history", charset="utf8mb4"
)
cur = conn.cursor()

# 查看各 binlog 的起始时间
logs = ["10_0_28_6-bin.000005", "10_0_28_6-bin.000006",
        "10_0_28_6-bin.000007", "10_0_28_6-bin.000008"]

for log in logs:
    print(f"\n=== {log} 前10条事件 ===")
    cur.execute(f"SHOW BINLOG EVENTS IN '{log}' LIMIT 10")
    for r in cur.fetchall():
        # (log_name, pos, event_type, server_id, end_log_pos, info)
        if r[2] in ("Format_desc", "Query", "Anonymous_Gtid"):
            print(f"  pos={r[1]:8d}  type={r[2]:20s}  info={str(r[5])[:80]}")

# 查看 000008 末尾事件（可能包含 DROP TABLE）
print("\n=== bin.000008 末尾事件 ===")
cur.execute("SHOW BINLOG EVENTS IN '10_0_28_6-bin.000008' LIMIT 999999")
events = cur.fetchall()
# 只看最后50个
for r in events[-30:]:
    print(f"  pos={r[1]:10d}  type={r[2]:20s}  info={str(r[5])[:100]}")

conn.close()
