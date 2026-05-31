"""
清理攻击者账户，加固 MySQL 配置
"""
import pymysql

conn = pymysql.connect(
    host='localhost', port=3306,
    user='root', password='root123',
    charset='utf8mb4'
)
cur = conn.cursor()
conn.autocommit(True)

print("=== 当前所有 MySQL 账户 ===")
cur.execute("SELECT user, host, password_expired FROM mysql.user ORDER BY user, host")
users = cur.fetchall()
for u in users:
    print(f"  user={u[0]}  host={u[1]}  pwd_expired={u[2]}")

# 删除攻击者创建的 root@% 账户（保留 root@localhost）
dangerous = [(u, h) for u, h, _ in users if u == 'root' and h != 'localhost']
if dangerous:
    for user, host in dangerous:
        print(f"\n[删除] DROP USER '{user}'@'{host}'")
        cur.execute(f"DROP USER %s@%s", (user, host))
    print("攻击者账户已删除")
else:
    print("\n未发现 root@% 等危险账户")

# 同时删除其他可疑的非标准账户（空用户名等）
cur.execute("SELECT user, host FROM mysql.user WHERE user = ''")
anon = cur.fetchall()
for user, host in anon:
    print(f"[删除匿名账户] DROP USER ''@'{host}'")
    cur.execute(f"DROP USER ''@%s", (host,))

# 确认 bind-address 配置（只能建议，不能直接改 my.ini 需重启）
print("\n=== 当前 bind-address 配置 ===")
cur.execute("SHOW VARIABLES LIKE 'bind_address'")
for r in cur.fetchall():
    print(f"  {r[0]} = {r[1]}")

print("\n=== 最终账户列表 ===")
cur.execute("SELECT user, host FROM mysql.user ORDER BY user, host")
for r in cur.fetchall():
    print(f"  {r[0]}@{r[1]}")

conn.close()
print("\n[OK] 账户清理完成")
