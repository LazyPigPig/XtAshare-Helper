import subprocess

tables = ["fund_price", "index_price", "stock_price"]

for table in tables:
    result = subprocess.run(
        [r"C:\Program Files\MySQL\MySQL Server 8.0\bin\mysql.exe", "-u", "root", "-proot123", "qmt_history", "-e", f"DESCRIBE {table};"],
        capture_output=True, text=True
    )
    print(f"\n{'='*40}")
    print(f"  表：{table}")
    print(f"{'='*40}")
    print(result.stdout)
