import subprocess

result = subprocess.run(
    [r"C:\Program Files\MySQL\MySQL Server 8.0\bin\mysql.exe", "-u", "root", "-proot123", "qmt_history", "-e",
     "SELECT * FROM fund_price WHERE code = '159509' ORDER BY timetag DESC LIMIT 10;"],
    capture_output=True, text=True
)
print(result.stdout)
