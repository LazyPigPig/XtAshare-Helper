import subprocess, json

def query(sql):
    r = subprocess.run(
        [r"C:\Program Files\MySQL\MySQL Server 8.0\bin\mysql.exe",
         "-u", "root", "-proot123", "qmt_history",
         "--batch", "--skip-column-names", "-e", sql],
        capture_output=True, text=True
    )
    return r.stdout.strip()

print("=== 数据时间范围 ===")
print(query("SELECT MIN(timetag), MAX(timetag), COUNT(*) FROM index_price;"))

print("\n=== 共有多少 code ===")
print(query("SELECT COUNT(DISTINCT code) FROM index_price;"))

print("\n=== 数据量最多的10个 code ===")
print(query("SELECT code, COUNT(*) as cnt FROM index_price GROUP BY code ORDER BY cnt DESC LIMIT 10;"))

print("\n=== 样本数据（000001） ===")
print(query("SELECT * FROM index_price WHERE code LIKE '000001%' ORDER BY timetag DESC LIMIT 5;"))

print("\n=== code 后缀格式样本 ===")
print(query("SELECT DISTINCT code FROM index_price LIMIT 20;"))
