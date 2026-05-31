import pymysql, sys
sys.stdout.reconfigure(encoding='utf-8')

conn = pymysql.connect(host='localhost', port=3306, user='root', password='root123', charset='utf8mb4')
cur = conn.cursor()

# 查看当前 root 用户的 host 配置
cur.execute("SELECT user, host FROM mysql.user WHERE user='root';")
rows = cur.fetchall()
print("Current root accounts:")
for r in rows:
    print(f"  user={r[0]}  host={r[1]}")

# 允许 root 从任意IP登录
cur.execute("CREATE USER IF NOT EXISTS 'root'@'%' IDENTIFIED WITH mysql_native_password BY 'root123';")
cur.execute("GRANT ALL PRIVILEGES ON *.* TO 'root'@'%' WITH GRANT OPTION;")
cur.execute("FLUSH PRIVILEGES;")
conn.commit()

print("\n[OK] root@'%' granted, remote access enabled.")

# 再次验证
cur.execute("SELECT user, host FROM mysql.user WHERE user='root';")
rows = cur.fetchall()
print("Updated root accounts:")
for r in rows:
    print(f"  user={r[0]}  host={r[1]}")

conn.close()
