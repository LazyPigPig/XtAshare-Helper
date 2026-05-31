import subprocess
result = subprocess.run(
    [r"C:\Program Files\MySQL\MySQL Server 8.0\bin\mysql.exe", "-u", "root", "-proot123", "-e", "SHOW DATABASES;"],
    capture_output=True, text=True
)
print("STDOUT:", result.stdout)
print("STDERR:", result.stderr)
print("Return code:", result.returncode)
